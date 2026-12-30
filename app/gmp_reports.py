import io
from datetime import datetime
from typing import Any, Dict, List

import pandas as pd

from app.config import REPORTS_DIR
from app.db import execute, query_all, query_one, write_log
from app.reports import _style_workbook

GMP_FIELD_DEFS = [
    ("hostname", "hostname"),
    ("ip_address", "ip地址"),
    ("asset_tag", "计算机资产号"),
    ("serial_number", "计算机序列号"),
    ("model", "计算机型号"),
    ("location", "基地位置"),
    ("building", "楼号"),
    ("room", "房间号"),
    ("department", "部门"),
    ("system_owner", "systemowner"),
    ("system_owner_name", "systemowner（姓名）"),
    ("is_vendor_pc", "是否供应商电脑"),
    ("is_gmp", "是否GMP"),
    ("instrument_name", "连接仪器名称"),
    ("instrument_software", "仪器软件名称和版本号"),
    ("instrument_code", "仪器编号"),
    ("instrument_asset_tag", "仪器设备资产号"),
    ("onsite_person", "onsite人员"),
    ("notes", "备注"),
    ("security_exception", "安全例外"),
    ("hide_recycle_bin", "隐藏回收站"),
    ("mac_address", "MAC地址"),
    ("os_name", "系统版本"),
    ("os_version", "版本号"),
    ("sep_version", "sep版本"),
    ("has_usb_permission", "是否有usb权限"),
    ("no_local_admin", "没有本地管理员权限"),
    ("anti_delete_enabled", "设置防删除"),
    ("sccm_status", "SCCM状态"),
]

GMP_HEADER_MAP: Dict[str, str] = {}
for col, label in GMP_FIELD_DEFS:
    GMP_HEADER_MAP[col.lower()] = col
    GMP_HEADER_MAP[label.lower()] = col
# Extra common header aliases
GMP_HEADER_MAP.update({
    "ip": "ip_address",
    "mac": "mac_address",
    "固资号": "asset_tag",
    "资产编号": "asset_tag",
    "序列号": "serial_number",
    "sn": "serial_number",
    "型号": "model",
    "位置": "location",
    "systemowner(姓名)": "system_owner_name",
    "systemowner姓名": "system_owner_name",
    "system owner": "system_owner",
    "onsite": "onsite_person",
    "sep": "sep_version",
    "usb权限": "has_usb_permission",
    "sccm": "sccm_status",
})

WRITABLE_FIELDS = [f[0] for f in GMP_FIELD_DEFS]


def existing_columns(table: str) -> List[str]:
    rows = query_all(
        "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s",
        (table,),
    )
    return [r["COLUMN_NAME"] for r in rows]


def active_gmp_fields() -> List[tuple]:
    cols = set(existing_columns("gmp_assets"))
    return [(c, l) for c, l in GMP_FIELD_DEFS if c in cols]


def get_gmp_stats() -> Dict[str, Any]:
    cols = set(existing_columns("gmp_assets"))
    if not cols:
        return {
            "total": 0,
            "gmp_count": 0,
            "vendor_count": 0,
            "usb_enabled_count": 0,
            "has_local_admin_count": 0,
            "anti_delete_count": 0,
            "by_sccm": [],
            "by_department": [],
        }
    def _sum_flag(col: str, val: str, alias: str) -> str:
        return f"SUM(CASE WHEN `{col}`='{val}' THEN 1 ELSE 0 END) AS {alias}" if col in cols else f"0 AS {alias}"

    row = query_one(
        f"""
        SELECT
            COUNT(*) AS total,
            {_sum_flag('is_gmp', '是', 'gmp_count')},
            {_sum_flag('is_vendor_pc', '是', 'vendor_count')},
            {_sum_flag('has_usb_permission', '是', 'usb_enabled_count')},
            {_sum_flag('no_local_admin', '否', 'has_local_admin_count')},
            {_sum_flag('anti_delete_enabled', '是', 'anti_delete_count')}
        FROM gmp_assets
        """
    ) or {}
    by_sccm = query_all("SELECT IF(COALESCE(sccm_status, '')='', '未填写', sccm_status) AS name, COUNT(*) AS cnt FROM gmp_assets GROUP BY 1 ORDER BY cnt DESC LIMIT 10") if "sccm_status" in cols else []
    by_dept = query_all("SELECT IF(COALESCE(department, '')='', '未填写', department) AS name, COUNT(*) AS cnt FROM gmp_assets GROUP BY 1 ORDER BY cnt DESC LIMIT 10") if "department" in cols else []
    return {
        "total": int(row.get("total") or 0),
        "gmp_count": int(row.get("gmp_count") or 0),
        "vendor_count": int(row.get("vendor_count") or 0),
        "usb_enabled_count": int(row.get("usb_enabled_count") or 0),
        "has_local_admin_count": int(row.get("has_local_admin_count") or 0),
        "anti_delete_count": int(row.get("anti_delete_count") or 0),
        "by_sccm": by_sccm,
        "by_department": by_dept,
    }


def generate_gmp_template() -> bytes:
    headers = [label for _, label in GMP_FIELD_DEFS]
    sample = {
        "hostname": "WX-GMP-HPLC01",
        "ip地址": "10.10.20.31",
        "计算机资产号": "FA2612000101",
        "计算机序列号": "PF3GMP001",
        "计算机型号": "ThinkCentre M75q",
        "基地位置": "无锡马山",
        "楼号": "A栋",
        "房间号": "302",
        "部门": "QC实验室",
        "systemowner": "zhangsan",
        "systemowner（姓名）": "张三",
        "是否供应商电脑": "否",
        "是否GMP": "是",
        "连接仪器名称": "高效液相色谱仪 HPLC",
        "仪器软件名称和版本号": "Empower 3 FR5",
        "仪器编号": "EQ-QC-001",
        "仪器设备资产号": "FA2110000609",
        "onsite人员": "李四",
        "备注": "示例行，导入前可删除",
        "安全例外": "禁用自动重启",
        "隐藏回收站": "是",
        "MAC地址": "AA:BB:CC:DD:EE:01",
        "系统版本": "Windows 10 IoT Enterprise LTSC",
        "版本号": "21H2",
        "sep版本": "14.3 RU8",
        "是否有usb权限": "否",
        "没有本地管理员权限": "是",
        "设置防删除": "是",
        "SCCM状态": "已纳管",
    }
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame([sample], columns=headers).to_excel(writer, sheet_name="GMP台账导入模板", index=False)
        _style_workbook(writer)
    return buf.getvalue()


def export_gmp_excel() -> Dict[str, Any]:
    import json
    from app.config import load_layouts
    from app.services import _attach_asset_anchors, _attach_custom_fields, _get_cf_defs, resolve_ref_value

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    filename = f"local-it_GMP台账_{now.strftime('%Y%m%d_%H%M%S')}.xlsx"
    filepath = REPORTS_DIR / filename

    fields = active_gmp_fields()
    raw_rows = query_all("SELECT * FROM gmp_assets ORDER BY id DESC")
    for r in raw_rows:
        _attach_custom_fields(r)
    _attach_asset_anchors(raw_rows)

    cf_defs = _get_cf_defs("gmp")
    saved_layout = load_layouts().get("gmp") or []
    ref_cols = [
        c for c in saved_layout
        if (c.get("is_ref") or str(c.get("key") or "").startswith("ref:")) and c.get("visible", True)
    ]

    headers = (
        [label for _, label in fields]
        + [d["label"] for d in cf_defs]
        + [f"[引用]{c.get('label') or c.get('ref_key')}" for c in ref_cols]
        + ["修改时间", "更新人", "最后修改时间", "最后修改人"]
    )
    out_rows: List[Dict[str, Any]] = []
    for r in raw_rows:
        item: Dict[str, Any] = {}
        for col, label in fields:
            item[label] = r.get(col, "")
        cf = r.get("custom_fields") or {}
        for d in cf_defs:
            item[d["label"]] = cf.get(d["field_key"], "")
        for c in ref_cols:
            ref_lbl = f"[引用]{c.get('label') or c.get('ref_key')}"
            item[ref_lbl] = resolve_ref_value(r.get("linked_asset"), c.get("ref_key") or c["key"])
        item["修改时间"] = str(r.get("updated_at") or "")[:16]
        item["更新人"] = r.get("updated_by") or ""
        item["最后修改时间"] = str(r.get("last_modified_at") or "")[:16]
        item["最后修改人"] = r.get("last_modified_by") or ""
        out_rows.append(item)

    df = pd.DataFrame(out_rows, columns=headers) if out_rows else pd.DataFrame(columns=headers)

    stats = get_gmp_stats()
    df_sum = pd.DataFrame([
        {"统计项": "生成时间", "数值": now.strftime("%Y-%m-%d %H:%M:%S")},
        {"统计项": "GMP台账总数", "数值": stats["total"]},
        {"统计项": "GMP设备数", "数值": stats["gmp_count"]},
        {"统计项": "供应商电脑数", "数值": stats["vendor_count"]},
        {"统计项": "开放USB权限数", "数值": stats["usb_enabled_count"]},
        {"统计项": "仍具本地管理员权限数", "数值": stats["has_local_admin_count"]},
        {"统计项": "已设置防删除数", "数值": stats["anti_delete_count"]},
    ])
    df_sccm = pd.DataFrame(stats["by_sccm"]).rename(columns={"name": "SCCM状态", "cnt": "数量"}) if stats["by_sccm"] else pd.DataFrame(columns=["SCCM状态", "数量"])
    df_dept = pd.DataFrame(stats["by_department"]).rename(columns={"name": "部门", "cnt": "数量"}) if stats["by_department"] else pd.DataFrame(columns=["部门", "数量"])

    with pd.ExcelWriter(filepath, engine="openpyxl") as writer:
        df_sum.to_excel(writer, sheet_name="GMP合规汇总", index=False)
        df_sccm.to_excel(writer, sheet_name="SCCM状态统计", index=False)
        df_dept.to_excel(writer, sheet_name="部门分布", index=False)
        df.to_excel(writer, sheet_name="GMP台账明细", index=False)
        _style_workbook(writer)

    return {
        "filename": filename,
        "title": "GMP计算机台账",
        "summary": f"共导出 {len(df)} 条 GMP 台账记录（GMP设备 {stats['gmp_count']} 台，开放USB {stats['usb_enabled_count']} 台）。",
        "url": f"/api/reports/download/{filename}",
    }


def import_gmp_file(filename: str, content: bytes, operator: str) -> Dict[str, Any]:
    if filename.lower().endswith(".csv"):
        df = pd.read_csv(io.BytesIO(content), dtype=str).fillna("")
    else:
        df = pd.read_excel(io.BytesIO(content), dtype=str).fillna("")

    rename_map = {}
    for col in df.columns:
        key = str(col).strip().lower()
        if key in GMP_HEADER_MAP:
            rename_map[col] = GMP_HEADER_MAP[key]
    df = df.rename(columns=rename_map)

    if "asset_tag" not in df.columns:
        raise ValueError("未找到「计算机资产号」列，请先下载 GMP 导入模板核对表头。")

    created = 0
    updated = 0
    errors: List[str] = []

    for idx, row in df.iterrows():
        tag = str(row.get("asset_tag", "")).strip()
        if not tag:
            continue
        vals: Dict[str, str] = {}
        for f in WRITABLE_FIELDS:
            v = str(row.get(f, "")).strip()
            vals[f] = v
        vals["is_vendor_pc"] = vals["is_vendor_pc"] or "否"
        vals["is_gmp"] = vals["is_gmp"] or "是"
        vals["hide_recycle_bin"] = vals["hide_recycle_bin"] or "否"
        vals["has_usb_permission"] = vals["has_usb_permission"] or "否"
        vals["no_local_admin"] = vals["no_local_admin"] or "是"
        vals["anti_delete_enabled"] = vals["anti_delete_enabled"] or "是"

        try:
            existing = query_one("SELECT id FROM gmp_assets WHERE asset_tag=%s", (tag,))
            if existing:
                set_clause = ", ".join(f"{f}=%s" for f in WRITABLE_FIELDS)
                params = [vals[f] for f in WRITABLE_FIELDS] + [operator, operator, existing["id"]]
                execute(
                    f"UPDATE gmp_assets SET {set_clause}, updated_by=%s, last_modified_by=%s, last_modified_at=NOW() WHERE id=%s",
                    tuple(params),
                )
                updated += 1
            else:
                cols = ", ".join(WRITABLE_FIELDS)
                placeholders = ", ".join(["%s"] * len(WRITABLE_FIELDS))
                params = [vals[f] for f in WRITABLE_FIELDS] + [operator, operator]
                gid = execute(
                    f"INSERT INTO gmp_assets ({cols}, updated_by, last_modified_by, last_modified_at) VALUES ({placeholders}, %s, %s, NOW())",
                    tuple(params),
                )
                created += 1
                write_log(gid, tag, "GMP导入", operator, vals.get("system_owner_name", ""), note=f"来源: {filename}")
        except Exception as exc:
            errors.append(f"第 {idx + 2} 行 ({tag}): {exc}")

    return {"created": created, "updated": updated, "error_count": len(errors), "errors": errors[:20]}
