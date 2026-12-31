import calendar
import io
import json
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.config import REPORTS_DIR
from app.db import execute, query_all, query_one, write_log


def _asset_existing_cols() -> set:
    rows = query_all(
        "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='assets'"
    )
    return {r["COLUMN_NAME"] for r in rows}


ASSET_EXPORT_COLS = [
    ("asset_tag", "固资号"),
    ("serial_number", "序列号(SN)"),
    ("name", "资产名称"),
    ("category", "分类"),
    ("brand", "品牌"),
    ("model", "型号"),
    ("status", "状态"),
    ("employee_name", "领用人"),
    ("department", "所属部门"),
    ("location", "存放位置"),
    ("purchase_date", "采购日期"),
    ("purchase_cost", "采购金额"),
    ("warranty_months", "保修(月)"),
    ("specs", "配置规格"),
    ("notes", "备注"),
]


def _asset_cf_defs() -> List[Dict[str, Any]]:
    try:
        return query_all("SELECT field_key, label FROM custom_field_defs WHERE scope='asset' ORDER BY sort_order ASC, id ASC")
    except Exception:
        return []

HEADER_MAP = {
    "固资号": "asset_tag",
    "资产编号": "asset_tag",
    "资产标签": "asset_tag",
    "asset_tag": "asset_tag",
    "序列号": "serial_number",
    "sn": "serial_number",
    "serial": "serial_number",
    "serial_number": "serial_number",
    "资产名称": "name",
    "名称": "name",
    "name": "name",
    "分类": "category",
    "设备类型": "category",
    "category": "category",
    "品牌": "brand",
    "厂商": "brand",
    "brand": "brand",
    "型号": "model",
    "model": "model",
    "状态": "status",
    "status": "status",
    "领用人": "employee_name",
    "使用人": "employee_name",
    "保管人": "employee_name",
    "employee_name": "employee_name",
    "部门": "department",
    "所属部门": "department",
    "department": "department",
    "位置": "location",
    "存放位置": "location",
    "location": "location",
    "采购日期": "purchase_date",
    "购买日期": "purchase_date",
    "purchase_date": "purchase_date",
    "采购金额": "purchase_cost",
    "价格": "purchase_cost",
    "原值": "purchase_cost",
    "purchase_cost": "purchase_cost",
    "保修(月)": "warranty_months",
    "保修月数": "warranty_months",
    "warranty_months": "warranty_months",
    "配置": "specs",
    "配置规格": "specs",
    "specs": "specs",
    "备注": "notes",
    "notes": "notes",
}


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_excel_value(val: Any) -> Any:
    """Neutralize Excel formula injection (CSV/XLSX DDE/formula payloads) on string values."""
    if not isinstance(val, str) or not val:
        return val
    stripped = val.lstrip(" ")
    if stripped and stripped[0] in _FORMULA_PREFIXES:
        return "'" + val
    return val


def _style_workbook(writer: pd.ExcelWriter) -> None:
    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    for ws in writer.book.worksheets:
        if ws.max_row == 0 or ws.max_column == 0:
            continue
        # Neutralize formula injection across all data rows before styling
        for row_idx in range(2, ws.max_row + 1):
            for col_idx in range(1, ws.max_column + 1):
                cell = ws.cell(row=row_idx, column=col_idx)
                if isinstance(cell.value, str):
                    safe_val = sanitize_excel_value(cell.value)
                    if safe_val != cell.value:
                        cell.value = safe_val
                        cell.data_type = "s"
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for col_idx in range(1, ws.max_column + 1):
            col_letter = get_column_letter(col_idx)
            max_len = 10
            for row_idx in range(1, min(ws.max_row + 1, 200)):
                val = ws.cell(row=row_idx, column=col_idx).value
                if val is not None:
                    text = str(val)
                    length = sum(2 if ord(ch) > 127 else 1 for ch in text)
                    if length > max_len:
                        max_len = length
            ws.column_dimensions[col_letter].width = min(max_len + 3, 45)


def _table_exists(table_name: str) -> bool:
    row = query_one(
        "SELECT COUNT(*) AS cnt FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s",
        (table_name,),
    )
    return bool(row and int(row.get("cnt") or 0) > 0)


def get_overview_stats() -> Dict[str, Any]:
    emp_row = query_one("SELECT COUNT(*) AS total, SUM(CASE WHEN status='在职' THEN 1 ELSE 0 END) AS active_cnt FROM employees") or {}
    recent_logs = query_all(
        """
        SELECT id, scope, asset_tag, action, operator, target_employee, note, changes_json,
               DATE_FORMAT(created_at, '%Y-%m-%d %H:%i:%s') AS created_at
        FROM asset_logs
        ORDER BY id DESC
        LIMIT 15
        """
    )
    for lg in recent_logs:
        raw = lg.pop("changes_json", None)
        cnt = 0
        if raw:
            try:
                import json
                arr = json.loads(raw)
                cnt = len(arr) if isinstance(arr, list) else 0
            except Exception:
                cnt = 0
        lg["changes_count"] = cnt

    if not _table_exists("assets"):
        return {
            "total_assets": 0,
            "total_cost": 0.0,
            "month_new_assets": 0,
            "month_new_cost": 0.0,
            "employee_total": int(emp_row.get("total") or 0),
            "employee_active": int(emp_row.get("active_cnt") or 0),
            "by_status": [],
            "by_category": [],
            "by_department": [],
            "by_location": [],
            "recent_logs": recent_logs,
        }

    cols = _asset_existing_cols()
    has_cost = "purchase_cost" in cols
    cost_expr = "COALESCE(SUM(purchase_cost), 0)" if has_cost else "0"
    total_row = query_one(f"SELECT COUNT(*) AS total, {cost_expr} AS total_cost FROM assets") or {}
    now = datetime.now()
    month_start = now.strftime("%Y-%m-01 00:00:00")
    month_row = query_one(f"SELECT COUNT(*) AS cnt, {cost_expr} AS cost FROM assets WHERE created_at >= %s", (month_start,)) or {}
    by_status = query_all("SELECT IF(COALESCE(status, '')='', '未设定', status) AS name, COUNT(*) AS cnt FROM assets GROUP BY 1 ORDER BY cnt DESC") if "status" in cols else []
    if "category" in cols:
        by_category = query_all(
            f"SELECT IF(COALESCE(category, '')='', '未分类', category) AS name, COUNT(*) AS cnt, {cost_expr} AS cost FROM assets GROUP BY 1 ORDER BY cnt DESC LIMIT 12"
        )
        for r in by_category:
            r["cost"] = round(float(r.get("cost") or 0), 2)
    else:
        by_category = []
    by_dept = query_all("SELECT IF(COALESCE(department, '')='', '未分配部门', department) AS name, COUNT(*) AS cnt FROM assets GROUP BY 1 ORDER BY cnt DESC LIMIT 10") if "department" in cols else []
    by_location = query_all("SELECT IF(COALESCE(location, '')='', '未填写位置', location) AS name, COUNT(*) AS cnt FROM assets GROUP BY 1 ORDER BY cnt DESC LIMIT 10") if "location" in cols else []
    return {
        "total_assets": int(total_row.get("total") or 0),
        "total_cost": round(float(total_row.get("total_cost") or 0), 2),
        "month_new_assets": int(month_row.get("cnt") or 0),
        "month_new_cost": round(float(month_row.get("cost") or 0), 2),
        "employee_total": int(emp_row.get("total") or 0),
        "employee_active": int(emp_row.get("active_cnt") or 0),
        "by_status": by_status,
        "by_category": by_category,
        "by_department": by_dept,
        "by_location": by_location,
        "recent_logs": recent_logs,
    }


def _assets_rows(where_sql: str = "", params: Optional[tuple] = None) -> List[Dict[str, Any]]:
    cols = _asset_existing_cols()
    select_parts = [f"`{c}` AS '{lbl}'" for c, lbl in ASSET_EXPORT_COLS if c in cols]
    if "custom_fields_json" in cols:
        select_parts.append("custom_fields_json")
    if "last_checkout_at" in cols:
        select_parts.append("DATE_FORMAT(last_checkout_at, '%%Y-%%m-%%d %%H:%%i') AS '最近领用时间'")
    if "last_checkin_at" in cols:
        select_parts.append("DATE_FORMAT(last_checkin_at, '%%Y-%%m-%%d %%H:%%i') AS '最近归还时间'")
    if "created_at" in cols:
        select_parts.append("DATE_FORMAT(created_at, '%%Y-%%m-%%d %%H:%%i') AS '录入时间'")
    sql = f"SELECT {', '.join(select_parts)} FROM assets"
    if where_sql:
        sql += " WHERE " + where_sql
    sql += " ORDER BY id DESC"
    if not params:
        sql = sql.replace("%%", "%")
    rows = query_all(sql, params)
    cf_defs = _asset_cf_defs()
    for r in rows:
        raw_cf = r.pop("custom_fields_json", None)
        cf_map: Dict[str, Any] = {}
        if raw_cf:
            try:
                parsed = json.loads(raw_cf)
                if isinstance(parsed, dict):
                    cf_map = parsed
            except Exception:
                cf_map = {}
        for d in cf_defs:
            r[d["label"]] = cf_map.get(d["field_key"], "")
    return rows


_REPORT_TYPE_ALIASES = {
    "all": "full_ledger",
    "weekly": "weekly_report",
    "monthly": "monthly_report",
    "annual": "annual_report",
}


def generate_report(report_type: str, year: Optional[int] = None, month: Optional[int] = None) -> Dict[str, Any]:
    raw_type = str(report_type or "").strip()
    report_type = _REPORT_TYPE_ALIASES.get(raw_type, raw_type)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    y = int(year or now.year)
    m = int(month or now.month)
    ts = now.strftime("%Y%m%d_%H%M%S")
    stats = get_overview_stats()

    if report_type == "full_ledger":
        filename = f"local-it_全量资产台账_{ts}.xlsx"
        filepath = REPORTS_DIR / filename
        rows = _assets_rows()
        df_all = pd.DataFrame(rows) if rows else pd.DataFrame(columns=["固资号", "序列号(SN)", "资产名称", "分类", "品牌", "型号", "状态", "领用人", "所属部门", "存放位置", "采购日期", "采购金额", "保修(月)", "配置规格", "备注", "最近领用时间", "最近归还时间", "录入时间"])
        df_summary = pd.DataFrame([
            {"统计项": "生成时间", "数值": now.strftime("%Y-%m-%d %H:%M:%S")},
            {"统计项": "资产总数", "数值": stats["total_assets"]},
            {"统计项": "采购总金额", "数值": stats["total_cost"]},
        ])
        df_status = pd.DataFrame(stats["by_status"]).rename(columns={"name": "状态", "cnt": "数量"}) if stats["by_status"] else pd.DataFrame(columns=["状态", "数量"])
        df_cat = pd.DataFrame(stats["by_category"]).rename(columns={"name": "分类", "cnt": "数量"}) if stats["by_category"] else pd.DataFrame(columns=["分类", "数量"])
        df_dept = pd.DataFrame(stats["by_department"]).rename(columns={"name": "部门", "cnt": "数量"}) if stats["by_department"] else pd.DataFrame(columns=["部门", "数量"])

        with pd.ExcelWriter(filepath, engine="openpyxl") as writer:
            df_summary.to_excel(writer, sheet_name="汇总概览", index=False)
            df_status.to_excel(writer, sheet_name="按状态统计", index=False)
            df_cat.to_excel(writer, sheet_name="按分类统计", index=False)
            df_dept.to_excel(writer, sheet_name="按部门统计", index=False)
            df_all.to_excel(writer, sheet_name="资产明细台账", index=False)
            _style_workbook(writer)

        return {
            "report_type": report_type,
            "filename": filename,
            "title": "IT资产全量台账",
            "summary": f"共导出 {len(df_all)} 台资产记录，累计采购金额 ¥{stats['total_cost']:.2f}。",
        }

    if report_type == "weekly_report":
        from datetime import timedelta
        end_dt_obj = now
        start_dt_obj = now - timedelta(days=6)
        start_dt = start_dt_obj.strftime("%Y-%m-%d 00:00:00")
        end_dt = end_dt_obj.strftime("%Y-%m-%d 23:59:59")
        label_range = f"{start_dt_obj.strftime('%Y%m%d')}_{end_dt_obj.strftime('%Y%m%d')}"
        filename = f"local-it_周报_{label_range}_{ts}.xlsx"
        filepath = REPORTS_DIR / filename

        new_rows = _assets_rows("created_at BETWEEN %s AND %s", (start_dt, end_dt)) if _table_exists("assets") else []
        log_rows = query_all(
            """
            SELECT DATE_FORMAT(created_at, '%%Y-%%m-%%d %%H:%%i') AS '操作时间',
                   scope AS '所属模块', asset_tag AS '编号', action AS '操作类型',
                   operator AS '操作人', target_employee AS '涉及人员', note AS '摘要'
            FROM asset_logs
            WHERE created_at BETWEEN %s AND %s
            ORDER BY created_at DESC
            """,
            (start_dt, end_dt),
        )
        mt_rows = query_all(
            """
            SELECT asset_tag AS '资产编号', issue_desc AS '故障描述', vendor AS '维修商',
                   cost AS '费用', status AS '状态', reported_by AS '登记人',
                   DATE_FORMAT(created_at, '%%Y-%%m-%%d %%H:%%i') AS '登记时间'
            FROM maintenance_tickets
            WHERE created_at BETWEEN %s AND %s
            ORDER BY id DESC
            """,
            (start_dt, end_dt),
        ) if _table_exists("maintenance_tickets") else []
        ln_rows = query_all(
            """
            SELECT asset_tag AS '资产编号', borrower AS '借用人', department AS '部门',
                   expected_return_date AS '预计归还', status AS '状态', operator AS '经办人',
                   DATE_FORMAT(created_at, '%%Y-%%m-%%d %%H:%%i') AS '借出时间'
            FROM loan_records
            WHERE created_at BETWEEN %s AND %s
            ORDER BY id DESC
            """,
            (start_dt, end_dt),
        ) if _table_exists("loan_records") else []

        df_new = pd.DataFrame(new_rows) if new_rows else pd.DataFrame(columns=["固资号", "序列号(SN)", "型号", "状态", "领用人", "部门", "采购金额", "录入时间"])
        df_logs = pd.DataFrame(log_rows) if log_rows else pd.DataFrame(columns=["操作时间", "所属模块", "编号", "操作类型", "操作人", "涉及人员", "摘要"])
        df_act = df_logs.groupby("操作类型").size().reset_index(name="次数").sort_values("次数", ascending=False) if not df_logs.empty else pd.DataFrame(columns=["操作类型", "次数"])
        df_mt = pd.DataFrame(mt_rows) if mt_rows else pd.DataFrame(columns=["资产编号", "故障描述", "维修商", "费用", "状态", "登记人", "登记时间"])
        df_ln = pd.DataFrame(ln_rows) if ln_rows else pd.DataFrame(columns=["资产编号", "借用人", "部门", "预计归还", "状态", "经办人", "借出时间"])
        df_sum = pd.DataFrame([
            {"统计项": "周报周期", "数值": f"{start_dt_obj.strftime('%Y-%m-%d')} 至 {end_dt_obj.strftime('%Y-%m-%d')}"},
            {"统计项": "生成时间", "数值": now.strftime("%Y-%m-%d %H:%M:%S")},
            {"统计项": "当前资产总数", "数值": stats["total_assets"]},
            {"统计项": "本周新增资产", "数值": len(df_new)},
            {"统计项": "本周变更操作次数", "数值": len(df_logs)},
            {"统计项": "本周维修登记数", "数值": len(df_mt)},
            {"统计项": "本周借用登记数", "数值": len(df_ln)},
        ])

        with pd.ExcelWriter(filepath, engine="openpyxl") as writer:
            df_sum.to_excel(writer, sheet_name="周报汇总", index=False)
            df_act.to_excel(writer, sheet_name="按操作类型统计", index=False)
            df_new.to_excel(writer, sheet_name="本周新增资产", index=False)
            df_mt.to_excel(writer, sheet_name="本周维修记录", index=False)
            df_ln.to_excel(writer, sheet_name="本周借用记录", index=False)
            df_logs.to_excel(writer, sheet_name="本周操作明细", index=False)
            _style_workbook(writer)

        return {
            "report_type": report_type,
            "filename": filename,
            "title": f"IT资产周报（{start_dt_obj.strftime('%m/%d')}-{end_dt_obj.strftime('%m/%d')}）",
            "summary": f"近 7 天新增资产 {len(df_new)} 台，维修登记 {len(df_mt)} 条，借用登记 {len(df_ln)} 条，共发生变更 {len(df_logs)} 次。",
        }

    if report_type == "monthly_report":
        last_day = calendar.monthrange(y, m)[1]
        start_dt = f"{y:04d}-{m:02d}-01 00:00:00"
        end_dt = f"{y:04d}-{m:02d}-{last_day:02d} 23:59:59"
        filename = f"local-it_月度报表_{y:04d}{m:02d}_{ts}.xlsx"
        filepath = REPORTS_DIR / filename

        new_rows = _assets_rows("created_at BETWEEN %s AND %s", (start_dt, end_dt))
        log_rows = query_all(
            """
            SELECT DATE_FORMAT(created_at, '%%Y-%%m-%%d %%H:%%i') AS '操作时间',
                   asset_tag AS '固资号', action AS '操作类型', operator AS '操作人',
                   target_employee AS '涉及员工', note AS '备注'
            FROM asset_logs
            WHERE created_at BETWEEN %s AND %s
            ORDER BY created_at DESC
            """,
            (start_dt, end_dt),
        )
        df_new = pd.DataFrame(new_rows) if new_rows else pd.DataFrame(columns=["固资号", "序列号(SN)", "型号", "状态", "领用人", "部门", "采购金额", "录入时间"])
        df_logs = pd.DataFrame(log_rows) if log_rows else pd.DataFrame(columns=["操作时间", "固资号", "操作类型", "操作人", "涉及员工", "备注"])
        df_act = df_logs.groupby("操作类型").size().reset_index(name="次数").sort_values("次数", ascending=False) if not df_logs.empty else pd.DataFrame(columns=["操作类型", "次数"])
        df_sum = pd.DataFrame([
            {"统计项": "报表周期", "数值": f"{y:04d}年{m:02d}月"},
            {"统计项": "生成时间", "数值": now.strftime("%Y-%m-%d %H:%M:%S")},
            {"统计项": "当前资产总数", "数值": stats["total_assets"]},
            {"统计项": "本月新增资产数", "数值": len(df_new)},
            {"统计项": "本月变更操作次数", "数值": len(df_logs)},
            {"统计项": "累计采购总金额", "数值": stats["total_cost"]},
        ])

        with pd.ExcelWriter(filepath, engine="openpyxl") as writer:
            df_sum.to_excel(writer, sheet_name="月度汇总", index=False)
            df_act.to_excel(writer, sheet_name="按操作类型统计", index=False)
            df_new.to_excel(writer, sheet_name="本月新增资产", index=False)
            df_logs.to_excel(writer, sheet_name="本月操作明细", index=False)
            _style_workbook(writer)

        return {
            "report_type": report_type,
            "filename": filename,
            "title": f"{y:04d}年{m:02d}月 IT资产月度报表",
            "summary": f"本月新增 {len(df_new)} 台，发生变更 {len(df_logs)} 次；当前资产总数 {stats['total_assets']} 台。",
        }

    if report_type == "annual_report":
        start_dt = f"{y:04d}-01-01 00:00:00"
        end_dt = f"{y:04d}-12-31 23:59:59"
        filename = f"local-it_年度报表_{y:04d}_{ts}.xlsx"
        filepath = REPORTS_DIR / filename

        new_rows = _assets_rows("created_at BETWEEN %s AND %s", (start_dt, end_dt))
        cost_trend_expr = "COALESCE(SUM(purchase_cost), 0)" if "purchase_cost" in _asset_existing_cols() else "0"
        trend_rows = query_all(
            f"""
            SELECT DATE_FORMAT(created_at, '%%Y-%%m') AS '月份',
                   COUNT(*) AS '新增数量',
                   {cost_trend_expr} AS '采购金额'
            FROM assets
            WHERE created_at BETWEEN %s AND %s
            GROUP BY DATE_FORMAT(created_at, '%%Y-%%m')
            ORDER BY DATE_FORMAT(created_at, '%%Y-%%m') ASC
            """,
            (start_dt, end_dt),
        )
        act_rows = query_all(
            """
            SELECT action AS '操作类型', COUNT(*) AS '年度操作次数'
            FROM asset_logs
            WHERE created_at BETWEEN %s AND %s
            GROUP BY action
            ORDER BY COUNT(*) DESC
            """,
            (start_dt, end_dt),
        )
        df_new = pd.DataFrame(new_rows) if new_rows else pd.DataFrame(columns=["固资号", "序列号(SN)", "型号", "状态", "领用人", "部门", "采购金额", "录入时间"])
        df_trend = pd.DataFrame(trend_rows) if trend_rows else pd.DataFrame(columns=["月份", "新增数量", "采购金额"])
        df_act = pd.DataFrame(act_rows) if act_rows else pd.DataFrame(columns=["操作类型", "年度操作次数"])
        df_status = pd.DataFrame(stats["by_status"]).rename(columns={"name": "状态", "cnt": "数量"}) if stats["by_status"] else pd.DataFrame(columns=["状态", "数量"])
        year_cost = float(df_new["采购金额"].fillna(0).astype(float).sum()) if (not df_new.empty and "采购金额" in df_new.columns) else 0.0
        df_sum = pd.DataFrame([
            {"统计项": "报表年度", "数值": f"{y:04d}年"},
            {"统计项": "生成时间", "数值": now.strftime("%Y-%m-%d %H:%M:%S")},
            {"统计项": "当前资产总数", "数值": stats["total_assets"]},
            {"统计项": "本年新增资产数", "数值": len(df_new)},
            {"统计项": "本年新增采购金额", "数值": round(year_cost, 2)},
            {"统计项": "累计采购总金额", "数值": stats["total_cost"]},
        ])

        with pd.ExcelWriter(filepath, engine="openpyxl") as writer:
            df_sum.to_excel(writer, sheet_name="年度汇总", index=False)
            df_trend.to_excel(writer, sheet_name="月度新增趋势", index=False)
            df_status.to_excel(writer, sheet_name="当前状态分布", index=False)
            df_act.to_excel(writer, sheet_name="年度操作统计", index=False)
            df_new.to_excel(writer, sheet_name="年度新增资产明细", index=False)
            _style_workbook(writer)

        return {
            "report_type": report_type,
            "filename": filename,
            "title": f"{y:04d}年 IT资产年度报表",
            "summary": f"{y:04d}年新增 {len(df_new)} 台，采购金额 ¥{year_cost:.2f}；当前总数 {stats['total_assets']} 台。",
        }

    raise ValueError(f"不支持的报表类型: {report_type}")


def generate_import_template() -> bytes:
    cols_existing = _asset_existing_cols()
    cf_defs = _asset_cf_defs()
    sample_defaults: Dict[str, Any] = {
        "asset_tag": ("固资号", "FA2612000001"),
        "serial_number": ("序列号(SN)", "PF3ABCDE"),
        "name": ("资产名称", "ThinkPad L14p"),
        "category": ("分类", "笔记本"),
        "brand": ("品牌", "Lenovo"),
        "model": ("型号", "ThinkPad L14p"),
        "status": ("状态", "在库"),
        "employee_name": ("领用人", ""),
        "department": ("所属部门", "IT部"),
        "location": ("存放位置", "无锡马山"),
        "purchase_date": ("采购日期", "2026-12-01"),
        "purchase_cost": ("采购金额", 6500),
        "warranty_months": ("保修(月)", 36),
        "specs": ("配置规格", "i7 / 32G / 1T"),
        "notes": ("备注", "示例行，导入前可删除"),
    }
    cols: List[str] = []
    sample_row: Dict[str, Any] = {}
    for col_key, (hdr, sample_v) in sample_defaults.items():
        if col_key in cols_existing:
            cols.append(hdr)
            sample_row[hdr] = sample_v
    for d in cf_defs:
        cols.append(d["label"])
        sample_row[d["label"]] = ""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame([sample_row], columns=cols).to_excel(writer, sheet_name="资产导入模板", index=False)
        _style_workbook(writer)
    return buf.getvalue()


def import_assets_file(filename: str, content: bytes, operator: str) -> Dict[str, Any]:
    from datetime import date as _date

    if filename.lower().endswith(".csv"):
        df = pd.read_csv(io.BytesIO(content), dtype=str).fillna("")
    else:
        df = pd.read_excel(io.BytesIO(content), dtype=str).fillna("")

    if len(df) > 10000:
        raise ValueError("单次导入最多支持 10,000 行，请分批导入")

    existing_cols = _asset_existing_cols()
    active_cols = [c for c, _ in ASSET_EXPORT_COLS if c in existing_cols]
    cf_defs = _asset_cf_defs()
    cf_col_map: Dict[Any, str] = {}
    rename_map: Dict[Any, str] = {}
    used_targets = set()
    for col in df.columns:
        key = str(col).strip().lower()
        matched_core = False
        for k, v in HEADER_MAP.items():
            if key == k.lower():
                if v not in used_targets:
                    rename_map[col] = v
                    used_targets.add(v)
                matched_core = True
                break
        if not matched_core:
            for d in cf_defs:
                if key in (d["label"].strip().lower(), d["field_key"].strip().lower(), f"cf:{d['field_key']}".lower()):
                    cf_col_map[col] = d["field_key"]
                    break
    df = df.rename(columns=rename_map)

    if "asset_tag" not in df.columns:
        raise ValueError("未找到「固资号」或「资产编号」列，请先下载导入模板核对表头。")

    present_core_cols = [c for c in active_cols if c in df.columns]

    def _cell_str(row_obj: Any, col_name: Any) -> str:
        val = row_obj.get(col_name, "")
        if isinstance(val, pd.Series):
            val = val.iloc[0] if len(val) else ""
        return str(val).strip()

    created = 0
    updated = 0
    errors: List[str] = []

    for idx, row in df.iterrows():
        tag = _cell_str(row, "asset_tag")
        if not tag:
            continue
        sn = _cell_str(row, "serial_number") if "serial_number" in df.columns else ""
        name = _cell_str(row, "name") if "name" in df.columns else ""
        cat = _cell_str(row, "category") if "category" in df.columns else ""
        brand = _cell_str(row, "brand") if "brand" in df.columns else ""
        model = _cell_str(row, "model") if "model" in df.columns else ""
        emp_name = _cell_str(row, "employee_name") if "employee_name" in df.columns else ""
        status_raw = _cell_str(row, "status") if "status" in df.columns else ""
        dept = _cell_str(row, "department") if "department" in df.columns else ""
        loc = _cell_str(row, "location") if "location" in df.columns else ""
        specs = _cell_str(row, "specs") if "specs" in df.columns else ""
        notes = _cell_str(row, "notes") if "notes" in df.columns else ""

        p_date_raw = _cell_str(row, "purchase_date")[:10] if "purchase_date" in df.columns else ""
        p_date: Optional[str] = None
        if p_date_raw and p_date_raw not in ("NaT", "nan", "None"):
            try:
                _date.fromisoformat(p_date_raw)
                p_date = p_date_raw
            except ValueError:
                errors.append(f"第 {idx + 2} 行 ({tag}): 采购日期格式无效 ({p_date_raw})")
                continue

        p_cost_raw = (_cell_str(row, "purchase_cost") if "purchase_cost" in df.columns else "").replace(",", "").replace("¥", "")
        try:
            p_cost = float(p_cost_raw) if p_cost_raw else None
        except ValueError:
            p_cost = None
        w_raw = _cell_str(row, "warranty_months") if "warranty_months" in df.columns else ""
        try:
            w_months = int(float(w_raw)) if w_raw else None
        except ValueError:
            w_months = None

        row_cf: Dict[str, Any] = {}
        for src_col, cf_key in cf_col_map.items():
            val = _cell_str(row, src_col)
            if val != "":
                row_cf[cf_key] = val

        val_map_non_empty: Dict[str, Any] = {
            "serial_number": sn,
            "name": name,
            "category": cat,
            "brand": brand,
            "model": model,
            "status": status_raw,
            "employee_name": emp_name,
            "department": dept,
            "location": loc,
            "purchase_date": p_date,
            "purchase_cost": p_cost,
            "warranty_months": w_months,
            "specs": specs,
            "notes": notes,
        }
        try:
            existing = query_one("SELECT id, custom_fields_json FROM assets WHERE asset_tag = %s", (tag,))
            if existing:
                upd_cols: List[str] = []
                upd_vals: List[Any] = []
                for c in present_core_cols:
                    if c == "asset_tag":
                        continue
                    v = val_map_non_empty.get(c)
                    if v is not None and v != "":
                        upd_cols.append(f"`{c}`=%s")
                        upd_vals.append(v)
                if "custom_fields_json" in existing_cols and row_cf:
                    merged_cf: Dict[str, Any] = {}
                    if existing.get("custom_fields_json"):
                        try:
                            parsed = json.loads(existing["custom_fields_json"])
                            if isinstance(parsed, dict):
                                merged_cf.update(parsed)
                        except Exception:
                            pass
                    merged_cf.update(row_cf)
                    upd_cols.append("custom_fields_json=%s")
                    upd_vals.append(json.dumps(merged_cf, ensure_ascii=False))
                if "updated_by" in existing_cols:
                    upd_cols.append("updated_by=%s")
                    upd_vals.append(operator)
                if upd_cols:
                    upd_vals.append(existing["id"])
                    execute(f"UPDATE assets SET {', '.join(upd_cols)} WHERE id=%s", tuple(upd_vals))
                    write_log(existing["id"], tag, "批量更新", operator, emp_name, note=f"来源文件: {filename}")
                updated += 1
            else:
                ins_val_map: Dict[str, Any] = {
                    "asset_tag": tag,
                    "serial_number": sn,
                    "name": name or model or tag,
                    "category": cat or "笔记本",
                    "brand": brand,
                    "model": model,
                    "status": status_raw or ("已领用" if emp_name else "在库"),
                    "employee_name": emp_name,
                    "department": dept,
                    "location": loc,
                    "purchase_date": p_date,
                    "purchase_cost": p_cost,
                    "warranty_months": w_months,
                    "specs": specs,
                    "notes": notes,
                }
                cf_json = json.dumps(row_cf, ensure_ascii=False)
                ins_cols = list(active_cols)
                ins_vals = [ins_val_map[c] for c in active_cols]
                if "custom_fields_json" in existing_cols:
                    ins_cols.append("custom_fields_json")
                    ins_vals.append(cf_json)
                if "updated_by" in existing_cols:
                    ins_cols.append("updated_by")
                    ins_vals.append(operator)
                col_sql = ", ".join(f"`{c}`" for c in ins_cols)
                ph_sql = ", ".join(["%s"] * len(ins_cols))
                aid = execute(f"INSERT INTO assets ({col_sql}) VALUES ({ph_sql})", tuple(ins_vals))
                created += 1
                write_log(aid, tag, "批量导入", operator, emp_name, note=f"来源文件: {filename}")
        except Exception as exc:
            errors.append(f"第 {idx + 2} 行 ({tag}): {exc}")

    return {"created": created, "updated": updated, "error_count": len(errors), "errors": errors[:20]}
