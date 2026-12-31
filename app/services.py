from datetime import date, datetime
import json
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.config import BRAND_DIR, load_layouts
from app.db import query_all, query_one, quote_ident, transaction, write_log
from app.gmp_reports import GMP_FIELD_DEFS, WRITABLE_FIELDS, active_gmp_fields, existing_columns

VALID_ASSET_STATUSES = {"在库", "已领用", "借用中", "维修中", "待回收", "已报废"}
VALID_MAINT_STATUSES = {"待处理", "维修中", "已完成", "无法修复"}


def validate_iso_date(raw: Optional[str], field_label: str = "日期") -> Optional[str]:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s.lower() in ("nat", "nan", "none"):
        return None
    part = s[:10]
    try:
        date.fromisoformat(part)
        return part
    except ValueError:
        raise HTTPException(status_code=400, detail=f"{field_label}格式无效（需 YYYY-MM-DD）：{s}")


def validate_non_negative_cost(raw: Any, field_label: str = "费用") -> float:
    if raw is None or str(raw).strip() == "":
        return 0.0
    try:
        val = float(raw)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"{field_label}必须是有效数字")
    if val < 0 or val != val:  # NaN check
        raise HTTPException(status_code=400, detail=f"{field_label}不能为负数")
    return round(val, 2)


def _cur_one(cur: Any, sql: str, params: Optional[tuple] = None) -> Optional[Dict[str, Any]]:
    if params:
        cur.execute(sql, params)
    else:
        cur.execute(sql)
    return cur.fetchone()


def _has_open_loan(cur: Any, tag: str) -> bool:
    row = _cur_one(cur, "SELECT id FROM loan_records WHERE asset_tag=%s AND status='借用中' LIMIT 1", (tag,))
    return bool(row)


def _has_open_maintenance(cur: Any, tag: str) -> bool:
    row = _cur_one(
        cur,
        "SELECT id FROM maintenance_tickets WHERE asset_tag=%s AND status IN ('待处理','维修中') LIMIT 1",
        (tag,),
    )
    return bool(row)


def validate_asset_status_transition(cur: Any, old: Dict[str, Any], new_status: str) -> str:
    old_status = str(old.get("status") or "在库").strip()
    target = str(new_status or old_status or "在库").strip()
    if target not in VALID_ASSET_STATUSES:
        raise HTTPException(status_code=400, detail=f"无效的资产状态：{target}")
    if target == old_status:
        return target
    tag = str(old.get("asset_tag") or "").strip()
    if old_status == "借用中" or _has_open_loan(cur, tag):
        raise HTTPException(status_code=400, detail=f"设备「{tag}」当前正在借用中，请先通过「借用归还」流程变更状态，禁止直接修改")
    if old_status == "维修中" or _has_open_maintenance(cur, tag):
        raise HTTPException(status_code=400, detail=f"设备「{tag}」存在未完结维修工单，请先通过「维修记录」完结或报废流程变更状态，禁止直接修改")
    if target == "借用中":
        raise HTTPException(status_code=400, detail="请通过「借用登记」将设备转为「借用中」，禁止直接修改状态")
    if target == "维修中":
        raise HTTPException(status_code=400, detail="请通过「维修登记」将设备转为「维修中」，禁止直接修改状态")
    return target


def op_checkout_asset(asset_id: int, employee_name: str, department: str, note: str, operator: str) -> Dict[str, Any]:
    emp = str(employee_name or "").strip()
    if not emp:
        raise HTTPException(status_code=400, detail="领用人不能为空")
    cols = set(existing_columns("assets"))
    with transaction() as cur:
        row = _cur_one(cur, "SELECT * FROM assets WHERE id=%s FOR UPDATE", (asset_id,))
        if not row:
            raise HTTPException(status_code=404, detail="资产不存在")
        if row.get("status") != "在库":
            raise HTTPException(status_code=400, detail=f"当前资产状态为「{row.get('status')}」，仅「在库」设备可领用")
        if _has_open_loan(cur, row["asset_tag"]) or _has_open_maintenance(cur, row["asset_tag"]):
            raise HTTPException(status_code=400, detail=f"设备「{row['asset_tag']}」仍有未完结借用/维修单，无法领用")
        if "department" in cols:
            dept = str(department or "").strip() or str(row.get("department") or "")
            cur.execute(
                "UPDATE assets SET status='已领用', employee_name=%s, department=%s, last_checkout_at=NOW(), updated_by=%s WHERE id=%s",
                (emp, dept, operator, asset_id),
            )
        else:
            cur.execute(
                "UPDATE assets SET status='已领用', employee_name=%s, last_checkout_at=NOW(), updated_by=%s WHERE id=%s",
                (emp, operator, asset_id),
            )
        write_log(asset_id, row["asset_tag"], "领用", operator, emp, note=str(note or "").strip(), cur=cur)
        return _cur_one(cur, "SELECT * FROM assets WHERE id=%s", (asset_id,)) or row


def op_checkin_asset(asset_id: int, location: str, target_status: str, note: str, operator: str) -> Dict[str, Any]:
    st = str(target_status or "在库").strip() or "在库"
    if st not in ("在库", "待回收"):
        raise HTTPException(status_code=400, detail=f"归还目标状态仅支持「在库」或「待回收」，不支持「{st}」")
    cols = set(existing_columns("assets"))
    with transaction() as cur:
        row = _cur_one(cur, "SELECT * FROM assets WHERE id=%s FOR UPDATE", (asset_id,))
        if not row:
            raise HTTPException(status_code=404, detail="资产不存在")
        cur_status = str(row.get("status") or "")
        if cur_status not in ("已领用", "借用中", "待回收"):
            raise HTTPException(status_code=400, detail=f"当前资产状态为「{cur_status}」，仅「已领用 / 借用中 / 待回收」设备可执行归还")
        if _has_open_maintenance(cur, row["asset_tag"]):
            raise HTTPException(status_code=400, detail=f"设备「{row['asset_tag']}」存在未完结维修单，请先处理维修单")
        if "location" in cols:
            loc = str(location or "").strip() or str(row.get("location") or "")
            cur.execute(
                "UPDATE assets SET status=%s, employee_id=NULL, employee_name='', location=%s, last_checkin_at=NOW(), updated_by=%s WHERE id=%s",
                (st, loc, operator, asset_id),
            )
        else:
            cur.execute(
                "UPDATE assets SET status=%s, employee_id=NULL, employee_name='', last_checkin_at=NOW(), updated_by=%s WHERE id=%s",
                (st, operator, asset_id),
            )
        cur.execute(
            "UPDATE loan_records SET status='已归还', actual_return_at=NOW() WHERE asset_tag=%s AND status='借用中'",
            (row["asset_tag"],),
        )
        write_log(asset_id, row["asset_tag"], "归还", operator, row.get("employee_name", ""), note=str(note or "").strip(), cur=cur)
        return _cur_one(cur, "SELECT * FROM assets WHERE id=%s", (asset_id,)) or row


def op_create_maintenance(
    asset_tag: str,
    issue_desc: str,
    vendor: str,
    cost: Any,
    status: str,
    notes: str,
    operator: str,
) -> Dict[str, Any]:
    tag = str(asset_tag or "").strip()
    issue = str(issue_desc or "").strip()
    if not tag or not issue:
        raise HTTPException(status_code=400, detail="资产编号与故障描述不能为空")
    st = str(status or "维修中").strip() or "维修中"
    if st not in ("待处理", "维修中"):
        raise HTTPException(status_code=400, detail=f"新建维修单初始状态仅支持「维修中」或「待处理」，不支持「{st}」")
    cost_val = validate_non_negative_cost(cost, "维修费用")
    with transaction() as cur:
        asset = _cur_one(cur, "SELECT id, asset_tag, status, employee_name FROM assets WHERE asset_tag=%s FOR UPDATE", (tag,))
        if not asset:
            raise HTTPException(status_code=404, detail=f"未找到已登记设备「{tag}」，请先在资产台账中入库")
        if asset.get("status") == "已报废":
            raise HTTPException(status_code=400, detail=f"设备「{tag}」已报废，无法登记送修")
        if asset.get("status") == "借用中" or _has_open_loan(cur, tag):
            raise HTTPException(status_code=400, detail=f"设备「{tag}」当前正在借用中，请先归还借用单后再登记送修")
        if _has_open_maintenance(cur, tag):
            raise HTTPException(status_code=400, detail=f"设备「{tag}」已有未完结的维修工单，请勿重复登记")
        cur.execute(
            """
            INSERT INTO maintenance_tickets (asset_tag, issue_desc, vendor, cost, status, reported_by, notes)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (tag, issue, str(vendor or "").strip(), cost_val, st, operator, str(notes or "").strip()),
        )
        mid = cur.lastrowid
        cur.execute("UPDATE assets SET status='维修中', updated_by=%s WHERE id=%s", (operator, asset["id"]))
        write_log(
            asset["id"],
            tag,
            "登记维修",
            operator,
            asset.get("employee_name", ""),
            scope="asset",
            note=f"{issue}（状态：{st}，工单 #{mid}）",
            cur=cur,
        )
        return _cur_one(cur, "SELECT * FROM maintenance_tickets WHERE id=%s", (mid,)) or {"id": mid, "asset_tag": tag}


def op_update_maintenance(
    ticket_id: int,
    status: str,
    cost: Any,
    vendor: Optional[str],
    notes: Optional[str],
    operator: str,
) -> Dict[str, Any]:
    st = str(status or "").strip()
    if st not in VALID_MAINT_STATUSES:
        raise HTTPException(status_code=400, detail=f"无效的维修单状态：{st}")
    with transaction() as cur:
        old = _cur_one(cur, "SELECT * FROM maintenance_tickets WHERE id=%s FOR UPDATE", (ticket_id,))
        if not old:
            raise HTTPException(status_code=404, detail="维修记录不存在")
        new_cost = float(old["cost"] or 0) if cost is None else validate_non_negative_cost(cost, "维修费用")
        new_vendor = old["vendor"] if vendor is None else str(vendor).strip()
        new_notes = old["notes"] if notes is None else str(notes).strip()
        done_sql = ", completed_at=NOW()" if st in ("已完成", "无法修复") else ""
        cur.execute(
            f"UPDATE maintenance_tickets SET status=%s, cost=%s, vendor=%s, notes=%s{done_sql} WHERE id=%s",
            (st, new_cost, new_vendor, new_notes, ticket_id),
        )
        asset = _cur_one(cur, "SELECT id, employee_name FROM assets WHERE asset_tag=%s FOR UPDATE", (old["asset_tag"],))
        if asset:
            if st == "已完成":
                cur.execute(
                    "UPDATE assets SET status='在库', employee_id=NULL, employee_name='', last_checkin_at=NOW(), updated_by=%s WHERE id=%s",
                    (operator, asset["id"]),
                )
            elif st == "无法修复":
                cur.execute(
                    "UPDATE assets SET status='已报废', employee_id=NULL, employee_name='', updated_by=%s WHERE id=%s",
                    (operator, asset["id"]),
                )
                cur.execute(
                    "UPDATE loan_records SET status='已归还', actual_return_at=NOW() WHERE asset_tag=%s AND status='借用中'",
                    (old["asset_tag"],),
                )
            elif st in ("待处理", "维修中"):
                cur.execute("UPDATE assets SET status='维修中', updated_by=%s WHERE id=%s", (operator, asset["id"]))
        write_log(
            asset["id"] if asset else None,
            old["asset_tag"],
            "维修更新",
            operator,
            (asset or {}).get("employee_name", ""),
            scope="asset",
            note=f"工单 #{ticket_id}：{old['status']} → {st}（费用 ¥{new_cost:.2f}）",
            cur=cur,
        )
        return _cur_one(cur, "SELECT * FROM maintenance_tickets WHERE id=%s", (ticket_id,)) or old


def op_delete_maintenance(ticket_id: int, operator: str) -> Dict[str, Any]:
    with transaction() as cur:
        old = _cur_one(cur, "SELECT * FROM maintenance_tickets WHERE id=%s FOR UPDATE", (ticket_id,))
        if not old:
            raise HTTPException(status_code=404, detail="维修记录不存在")
        asset = _cur_one(cur, "SELECT id, status FROM assets WHERE asset_tag=%s FOR UPDATE", (old["asset_tag"],))
        cur.execute("DELETE FROM maintenance_tickets WHERE id=%s", (ticket_id,))
        if old.get("status") in ("待处理", "维修中") and asset and asset.get("status") == "维修中":
            other = _cur_one(
                cur,
                "SELECT id FROM maintenance_tickets WHERE asset_tag=%s AND status IN ('待处理','维修中') LIMIT 1",
                (old["asset_tag"],),
            )
            if not other:
                cur.execute(
                    "UPDATE assets SET status='在库', employee_id=NULL, employee_name='', updated_by=%s WHERE id=%s",
                    (operator, asset["id"]),
                )
        write_log(
            asset["id"] if asset else None,
            old["asset_tag"],
            "删除维修记录",
            operator,
            scope="asset",
            note=f"删除工单 #{ticket_id}：{str(old.get('issue_desc') or '')[:120]}",
            cur=cur,
        )
    return {"ok": True}


def op_create_loan(
    asset_tag: str,
    borrower: str,
    department: str,
    expected_return_date: Optional[str],
    note: str,
    operator: str,
) -> Dict[str, Any]:
    tag = str(asset_tag or "").strip()
    b_name = str(borrower or "").strip()
    if not tag or not b_name:
        raise HTTPException(status_code=400, detail="资产编号与借用人不能为空")
    due = validate_iso_date(expected_return_date, "预计归还日期")
    with transaction() as cur:
        asset = _cur_one(cur, "SELECT id, asset_tag, status FROM assets WHERE asset_tag=%s FOR UPDATE", (tag,))
        if not asset:
            raise HTTPException(status_code=404, detail=f"未找到已登记设备「{tag}」，请先在资产台账中入库")
        if asset.get("status") != "在库":
            raise HTTPException(status_code=400, detail=f"设备「{tag}」当前状态为「{asset.get('status')}」，仅「在库」设备可借出")
        if _has_open_loan(cur, tag):
            raise HTTPException(status_code=400, detail=f"设备「{tag}」正在借用中，请勿重复借出")
        if _has_open_maintenance(cur, tag):
            raise HTTPException(status_code=400, detail=f"设备「{tag}」仍有未完结维修单，暂不可借出")
        cur.execute(
            """
            INSERT INTO loan_records (asset_tag, borrower, department, expected_return_date, status, operator, note)
            VALUES (%s, %s, %s, %s, '借用中', %s, %s)
            """,
            (tag, b_name, str(department or "").strip(), due, operator, str(note or "").strip()),
        )
        lid = cur.lastrowid
        cols = set(existing_columns("assets"))
        if "department" in cols:
            cur.execute(
                "UPDATE assets SET status='借用中', employee_name=%s, department=%s, last_checkout_at=NOW(), updated_by=%s WHERE id=%s",
                (b_name, str(department or "").strip(), operator, asset["id"]),
            )
        else:
            cur.execute(
                "UPDATE assets SET status='借用中', employee_name=%s, last_checkout_at=NOW(), updated_by=%s WHERE id=%s",
                (b_name, operator, asset["id"]),
            )
        write_log(
            asset["id"],
            tag,
            "借用登记",
            operator,
            b_name,
            scope="asset",
            note=f"借用单 #{lid} · 预计归还：{due or '未设定'} {str(note or '').strip()}".strip(),
            cur=cur,
        )
        return _cur_one(cur, "SELECT * FROM loan_records WHERE id=%s", (lid,)) or {"id": lid, "asset_tag": tag}


def op_return_loan(loan_id: int, operator: str) -> Dict[str, Any]:
    with transaction() as cur:
        old = _cur_one(cur, "SELECT * FROM loan_records WHERE id=%s FOR UPDATE", (loan_id,))
        if not old:
            raise HTTPException(status_code=404, detail="借用记录不存在")
        if old.get("status") == "已归还":
            return old
        cur.execute("UPDATE loan_records SET status='已归还', actual_return_at=NOW() WHERE id=%s", (loan_id,))
        asset = _cur_one(cur, "SELECT id FROM assets WHERE asset_tag=%s FOR UPDATE", (old["asset_tag"],))
        if asset:
            cur.execute(
                "UPDATE assets SET status='在库', employee_id=NULL, employee_name='', last_checkin_at=NOW(), updated_by=%s WHERE id=%s",
                (operator, asset["id"]),
            )
        write_log(
            asset["id"] if asset else None,
            old["asset_tag"],
            "借用归还",
            operator,
            old.get("borrower", ""),
            scope="asset",
            note=f"借用单 #{loan_id} 已归还入库",
            cur=cur,
        )
        return _cur_one(cur, "SELECT * FROM loan_records WHERE id=%s", (loan_id,)) or old


def op_delete_loan(loan_id: int, operator: str) -> Dict[str, Any]:
    with transaction() as cur:
        old = _cur_one(cur, "SELECT * FROM loan_records WHERE id=%s FOR UPDATE", (loan_id,))
        if not old:
            raise HTTPException(status_code=404, detail="借用记录不存在")
        asset = _cur_one(cur, "SELECT id, status FROM assets WHERE asset_tag=%s FOR UPDATE", (old["asset_tag"],))
        cur.execute("DELETE FROM loan_records WHERE id=%s", (loan_id,))
        if old.get("status") == "借用中" and asset and asset.get("status") in ("借用中", "已领用"):
            other = _cur_one(
                cur,
                "SELECT id FROM loan_records WHERE asset_tag=%s AND status='借用中' LIMIT 1",
                (old["asset_tag"],),
            )
            if not other:
                cur.execute(
                    "UPDATE assets SET status='在库', employee_id=NULL, employee_name='', updated_by=%s WHERE id=%s",
                    (operator, asset["id"]),
                )
        write_log(
            asset["id"] if asset else None,
            old["asset_tag"],
            "删除借用记录",
            operator,
            old.get("borrower", ""),
            scope="asset",
            note=f"删除借用单 #{loan_id}",
            cur=cur,
        )
    return {"ok": True}


def op_recover_asset(asset_id: int, operator: str) -> Dict[str, Any]:
    with transaction() as cur:
        old = _cur_one(cur, "SELECT * FROM assets WHERE id=%s FOR UPDATE", (asset_id,))
        if not old:
            raise HTTPException(status_code=404, detail="资产不存在")
        cur_status = str(old.get("status") or "")
        if cur_status == "在库":
            return {"ok": True, "already": True}
        if cur_status not in ("待回收", "已报废"):
            raise HTTPException(status_code=400, detail=f"当前资产状态为「{cur_status}」，仅「待回收 / 已报废」设备可恢复在库")
        if _has_open_loan(cur, old["asset_tag"]) or _has_open_maintenance(cur, old["asset_tag"]):
            raise HTTPException(status_code=400, detail=f"设备「{old['asset_tag']}」仍有未完结借用或维修单，无法直接恢复在库")
        cur.execute(
            "UPDATE assets SET status='在库', employee_id=NULL, employee_name='', last_checkin_at=NOW(), updated_by=%s WHERE id=%s",
            (operator, asset_id),
        )
        write_log(
            asset_id,
            old["asset_tag"],
            "回收至在库",
            operator,
            old.get("employee_name", ""),
            scope="asset",
            note=f"从「{cur_status}」恢复在库",
            cur=cur,
        )
    return {"ok": True}


def op_scrap_asset(asset_id: int, operator: str) -> Dict[str, Any]:
    with transaction() as cur:
        old = _cur_one(cur, "SELECT * FROM assets WHERE id=%s FOR UPDATE", (asset_id,))
        if not old:
            raise HTTPException(status_code=404, detail="资产不存在")
        if old.get("status") == "已报废":
            raise HTTPException(status_code=400, detail=f"资产「{old['asset_tag']}」已处于报废状态")
        cur.execute(
            "UPDATE assets SET status='已报废', employee_id=NULL, employee_name='', updated_by=%s WHERE id=%s",
            (operator, asset_id),
        )
        cur.execute(
            "UPDATE loan_records SET status='已归还', actual_return_at=NOW() WHERE asset_tag=%s AND status='借用中'",
            (old["asset_tag"],),
        )
        cur.execute(
            "UPDATE maintenance_tickets SET status='无法修复', completed_at=NOW() WHERE asset_tag=%s AND status IN ('待处理','维修中')",
            (old["asset_tag"],),
        )
        write_log(
            asset_id,
            old["asset_tag"],
            "转为报废",
            operator,
            old.get("employee_name", ""),
            scope="asset",
            note="资产标记为已报废（同步关闭未完结借用与维修单）",
            cur=cur,
        )
    return {"ok": True}


def op_delete_asset(asset_id: int, operator: str, note: str = "") -> bool:
    with transaction() as cur:
        old = _cur_one(cur, "SELECT * FROM assets WHERE id=%s FOR UPDATE", (asset_id,))
        if not old:
            return False
        tag = old["asset_tag"]
        if _has_open_loan(cur, tag):
            raise HTTPException(status_code=400, detail=f"设备「{tag}」存在未归还的借用单，请先办理归还后再删除")
        if _has_open_maintenance(cur, tag):
            raise HTTPException(status_code=400, detail=f"设备「{tag}」存在未完结的维修工单，请先完结或关闭维修单后再删除")
        cur.execute("DELETE FROM assets WHERE id=%s", (asset_id,))
        write_log(
            asset_id,
            tag,
            "删除",
            operator,
            old.get("employee_name", ""),
            before_obj=old,
            scope="asset",
            note=note,
            cur=cur,
        )
    return True

ASSET_LABELS = {
    "asset_tag": "固资号", "serial_number": "序列号(SN)", "name": "资产名称",
    "category": "分类", "brand": "品牌", "model": "型号", "status": "状态",
    "employee_name": "领用人", "department": "所属部门", "location": "存放位置",
    "purchase_date": "采购日期", "purchase_cost": "采购金额",
    "warranty_months": "保修(月)", "specs": "配置规格", "notes": "备注",
}

# Minimal 4-skeleton core architecture:
# - 2 cross-module anchor keys: asset_tag, serial_number
# - 2 minimal lifecycle flow-engine keys: status, employee_name
# All other descriptive columns (including department) and custom fields are freely addable/deletable.
ASSET_ANCHOR_KEYS = frozenset({"asset_tag", "serial_number"})
ASSET_ENGINE_KEYS = frozenset({"status", "employee_name"})
ASSET_CORE_LOCKED_KEYS = ASSET_ANCHOR_KEYS | ASSET_ENGINE_KEYS


def active_asset_columns() -> List[str]:
    existing = set(existing_columns("assets"))
    return [c for c in ASSET_LABELS.keys() if c in existing]


GMP_LABELS = dict(GMP_FIELD_DEFS)


EXCLUDED_AUDIT_KEYS = {"updated_at", "updated_by", "last_modified_at", "last_modified_by"}


GMP_DEFAULT_GROUPS = {
    "asset_tag": "基础与网络信息", "serial_number": "基础与网络信息", "hostname": "基础与网络信息",
    "ip_address": "基础与网络信息", "mac_address": "基础与网络信息", "model": "基础与网络信息",
    "location": "位置与归属", "building": "位置与归属", "room": "位置与归属",
    "department": "位置与归属", "system_owner": "位置与归属", "system_owner_name": "位置与归属",
    "onsite_person": "位置与归属", "is_vendor_pc": "位置与归属", "is_gmp": "位置与归属",
    "instrument_name": "连接仪器信息", "instrument_software": "连接仪器信息",
    "instrument_code": "连接仪器信息", "instrument_asset_tag": "连接仪器信息",
    "os_name": "系统与安全合规", "os_version": "系统与安全合规", "sep_version": "系统与安全合规",
    "sccm_status": "系统与安全合规", "has_usb_permission": "系统与安全合规",
    "no_local_admin": "系统与安全合规", "anti_delete_enabled": "系统与安全合规",
    "hide_recycle_bin": "系统与安全合规", "security_exception": "系统与安全合规",
    "notes": "其他信息",
}


GMP_DEFAULT_TYPES = {
    "is_vendor_pc": ("boolean", []), "is_gmp": ("boolean", []),
    "hide_recycle_bin": ("boolean", []), "has_usb_permission": ("boolean", []),
    "no_local_admin": ("boolean", []), "anti_delete_enabled": ("boolean", []),
}


ASSET_DEFAULT_GROUPS = {
    "asset_tag": "基础信息", "serial_number": "基础信息", "name": "基础信息",
    "category": "基础信息", "brand": "基础信息", "model": "基础信息", "status": "基础信息",
    "employee_name": "归属与位置", "department": "归属与位置", "location": "归属与位置",
    "purchase_date": "采购与维保", "purchase_cost": "采购与维保", "warranty_months": "采购与维保",
    "specs": "配置与备注", "notes": "配置与备注",
}


GMP_DEFAULT_KPI = {
    "is_gmp": (True, "是", "blue", "GMP设备"),
    "is_vendor_pc": (True, "是", "amber", "供应商电脑"),
    "has_usb_permission": (True, "是", "red", "开放USB权限"),
    "no_local_admin": (True, "否", "red", "仍具本地管理员"),
    "anti_delete_enabled": (True, "是", "green", "已设防删除"),
}


def _get_cf_defs(scope: str) -> List[Dict[str, Any]]:
    rows = query_all(
        "SELECT * FROM custom_field_defs WHERE scope=%s ORDER BY sort_order ASC, id ASC",
        (scope,),
    )
    out = []
    for r in rows:
        opts = []
        if r.get("options_json"):
            try:
                opts = json.loads(r["options_json"])
            except Exception:
                opts = []
        cats = []
        if r.get("categories_json"):
            try:
                parsed_cats = json.loads(r["categories_json"])
                if isinstance(parsed_cats, list):
                    cats = [str(c).strip() for c in parsed_cats if str(c).strip()]
            except Exception:
                cats = []
        out.append({
            "id": r["id"],
            "scope": r["scope"],
            "field_key": r["field_key"],
            "label": r["label"],
            "field_type": r["field_type"],
            "options": opts,
            "categories": cats,
            "sort_order": r["sort_order"],
        })
    return out


def _attach_custom_fields(row: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not row:
        return row
    raw = row.get("custom_fields_json")
    if raw:
        try:
            row["custom_fields"] = json.loads(raw)
        except Exception:
            row["custom_fields"] = {}
    else:
        row["custom_fields"] = {}
    return row


def _extract_row_sn(row: Dict[str, Any]) -> str:
    sn = str(row.get("serial_number") or "").strip()
    if sn:
        return sn
    cf = row.get("custom_fields")
    if isinstance(cf, dict):
        for k in ("serial_number", "sn", "SN", "序列号", "计算机序列号"):
            v = str(cf.get(k) or "").strip()
            if v:
                return v
    return ""


def _norm_label(label: str) -> str:
    return "".join(str(label or "").strip().lower().replace("（", "(").replace("）", ")").split())


def _resolved_asset_layout() -> List[Dict[str, Any]]:
    """Return effective master `asset` layout items (respecting saved order/labels/custom fields)."""
    defaults = _default_layout_items("asset")
    default_map = {item["key"]: item for item in defaults}
    saved = load_layouts().get("asset") or []
    result: List[Dict[str, Any]] = []
    seen = set()
    deleted_keys = set()
    for s in saved:
        k = s.get("key")
        if not k or k in EXCLUDED_AUDIT_KEYS:
            continue
        if s.get("deleted") and k not in ASSET_CORE_LOCKED_KEYS:
            deleted_keys.add(k)
            continue
        if k in default_map and k not in seen:
            item = dict(default_map[k])
            if s.get("label"):
                item["label"] = str(s["label"]).strip()
            if s.get("group"):
                item["group"] = str(s["group"]).strip()
            if "visible" in s:
                item["visible"] = bool(s.get("visible", True))
            result.append(item)
            seen.add(k)
    for item in defaults:
        if item["key"] not in seen and item["key"] not in deleted_keys:
            result.append(item)
    return result


def _format_anchor_payload(asset_row: Dict[str, Any], asset_layout: List[Dict[str, Any]], match_by: str) -> Dict[str, Any]:
    """Build dynamic master-asset anchor payload with ref_values, label lookup map, and ordered display_fields."""
    row = dict(asset_row)
    _attach_custom_fields(row)
    cf = row.get("custom_fields") or {}

    ref_values: Dict[str, str] = {}
    by_label: Dict[str, str] = {}
    display_fields: List[Dict[str, Any]] = []

    for item in asset_layout:
        k = item["key"]
        lbl = item.get("label") or k
        if item.get("is_custom") or str(k).startswith("cf:"):
            fk = item.get("field_key") or str(k).replace("cf:", "", 1)
            raw_v = cf.get(fk, "")
            val = "" if raw_v is None else str(raw_v).strip()
            ref_values[k] = val
            ref_values[fk] = val
        else:
            raw_v = row.get(k, "")
            val = "" if raw_v is None else str(raw_v).strip()
            if k == "purchase_date" and val:
                val = val[:10]
            ref_values[k] = val
        if lbl and val != "":
            by_label[_norm_label(lbl)] = val
        display_fields.append({
            "key": k,
            "label": lbl,
            "group": item.get("group") or "基础信息",
            "value": val,
        })

    # Common label aliases to boost cross-ledger auto-fill hit rate
    alias_map = {
        "资产号": "asset_tag", "固资号": "asset_tag", "计算机资产号": "asset_tag", "资产编号": "asset_tag",
        "序列号": "serial_number", "sn": "serial_number", "sn码": "serial_number", "计算机序列号": "serial_number", "序列号(sn)": "serial_number",
        "型号": "model", "计算机型号": "model", "设备型号": "model",
        "部门": "department", "所属部门": "department", "使用部门": "department",
        "位置": "location", "存放位置": "location", "基地位置": "location",
        "领用人": "employee_name", "使用人": "employee_name", "保管人": "employee_name",
        "资产名称": "name", "设备名称": "name", "名称": "name",
        "品牌": "brand", "厂商": "brand", "分类": "category", "设备分类": "category",
        "状态": "status", "当前状态": "status", "配置": "specs", "配置规格": "specs",
    }
    for alias, src_key in alias_map.items():
        if src_key in ref_values and ref_values[src_key] != "":
            by_label.setdefault(_norm_label(alias), ref_values[src_key])

    payload = {
        "id": row.get("id"),
        "asset_tag": str(row.get("asset_tag") or "").strip(),
        "serial_number": str(row.get("serial_number") or "").strip(),
        "status": str(row.get("status") or "").strip(),
        "employee_name": str(row.get("employee_name") or "").strip(),
        "department": str(row.get("department") or "").strip(),
        "name": str(row.get("name") or "").strip(),
        "category": str(row.get("category") or "").strip(),
        "brand": str(row.get("brand") or "").strip(),
        "model": str(row.get("model") or "").strip(),
        "location": str(row.get("location") or "").strip(),
        "custom_fields": cf,
        "match_by": match_by,
        "ref_values": ref_values,
        "by_label": by_label,
        "display_fields": display_fields,
    }
    return payload


def resolve_ref_value(linked_asset: Optional[Dict[str, Any]], ref_key: str) -> str:
    """Resolve a VLOOKUP reference key (e.g. 'status', 'location', 'cf:hostname') from linked_asset."""
    if not linked_asset or not ref_key:
        return ""
    clean = ref_key[4:] if ref_key.startswith("ref:") else ref_key
    rv = linked_asset.get("ref_values") or {}
    if clean in rv:
        return str(rv.get(clean) or "")
    if clean.startswith("cf:") and clean[3:] in rv:
        return str(rv.get(clean[3:]) or "")
    val = linked_asset.get(clean)
    return "" if val is None else str(val)


def resolve_master_asset(asset_tag: str = "", serial_number: str = "", q: str = "") -> Optional[Dict[str, Any]]:
    """Lookup a single master asset by asset_tag (priority 1) or serial_number (priority 2).
    Also falls back to matching serial_number when a scan/input passed via asset_tag misses."""
    tag = str(asset_tag or "").strip()
    sn = str(serial_number or "").strip()
    kw = str(q or "").strip()

    row = None
    match_by = "asset_tag"
    if tag:
        row = query_one("SELECT * FROM assets WHERE asset_tag=%s LIMIT 1", (tag,))
        if row:
            match_by = "asset_tag"
    if not row and sn:
        row = query_one("SELECT * FROM assets WHERE LOWER(TRIM(serial_number))=LOWER(%s) AND TRIM(serial_number)<>'' LIMIT 1", (sn,))
        if row:
            match_by = "serial_number"
    if not row and tag and not sn:
        row = query_one("SELECT * FROM assets WHERE LOWER(TRIM(serial_number))=LOWER(%s) AND TRIM(serial_number)<>'' LIMIT 1", (tag,))
        if row:
            match_by = "serial_number"
    if not row and kw:
        row = query_one("SELECT * FROM assets WHERE asset_tag=%s LIMIT 1", (kw,))
        if row:
            match_by = "asset_tag"
        else:
            row = query_one("SELECT * FROM assets WHERE LOWER(TRIM(serial_number))=LOWER(%s) AND TRIM(serial_number)<>'' LIMIT 1", (kw,))
            if row:
                match_by = "serial_number"
    if not row:
        return None
    asset_layout = _resolved_asset_layout()
    return _format_anchor_payload(row, asset_layout, match_by)


def _attach_asset_anchors(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Batch-resolve weak anchors to master `assets` table: asset_tag first, serial_number fallback."""
    if not rows:
        return rows
    tags = {str(r.get("asset_tag") or "").strip() for r in rows if str(r.get("asset_tag") or "").strip()}
    sns = {_extract_row_sn(r) for r in rows if _extract_row_sn(r)}
    if not tags and not sns:
        for r in rows:
            r["linked_asset"] = None
        return rows

    conds: List[str] = []
    params: List[Any] = []
    if tags:
        conds.append("asset_tag IN (" + ",".join(["%s"] * len(tags)) + ")")
        params.extend(tags)
    if sns:
        conds.append("LOWER(TRIM(serial_number)) IN (" + ",".join(["LOWER(%s)"] * len(sns)) + ")")
        params.extend(sns)

    by_tag: Dict[str, Dict[str, Any]] = {}
    by_sn: Dict[str, Dict[str, Any]] = {}
    asset_layout: List[Dict[str, Any]] = []
    try:
        asset_layout = _resolved_asset_layout()
        matched = query_all(
            f"SELECT * FROM assets WHERE {' OR '.join(conds)}",
            tuple(params),
        )
        for a in matched:
            t = str(a.get("asset_tag") or "").strip()
            s = str(a.get("serial_number") or "").strip().lower()
            if t:
                by_tag[t] = a
            if s:
                by_sn[s] = a
    except Exception:
        pass

    for r in rows:
        t = str(r.get("asset_tag") or "").strip()
        s = _extract_row_sn(r).lower()
        if t and t in by_tag:
            r["linked_asset"] = _format_anchor_payload(by_tag[t], asset_layout, "asset_tag")
        elif s and s in by_sn:
            r["linked_asset"] = _format_anchor_payload(by_sn[s], asset_layout, "serial_number")
        else:
            r["linked_asset"] = None
    return rows


def _merged_labels(scope: str) -> Dict[str, str]:
    if scope == "asset":
        labels = dict(ASSET_LABELS)
    elif scope == "gmp":
        labels = dict(GMP_LABELS)
    else:
        labels = {"asset_tag": "固资号 / 编号", "serial_number": "序列号 (SN)"}
    for d in _get_cf_defs(scope):
        labels[d["field_key"]] = d["label"]
    return labels


def _brand_response(cfg: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(cfg)
    fname = out.get("logo_filename") or ""
    if fname and (BRAND_DIR / fname).exists():
        out["logo_url"] = f"/api/brand/logo?v={int((BRAND_DIR / fname).stat().st_mtime)}"
    else:
        out["logo_url"] = ""
    return out


def _get_module(module_key: str) -> Optional[Dict[str, Any]]:
    return query_one("SELECT * FROM ledger_modules WHERE module_key=%s", (module_key.strip(),))


def _require_module(module_key: str) -> Dict[str, Any]:
    mod = _get_module(module_key)
    if not mod:
        raise HTTPException(status_code=404, detail=f"台账模块「{module_key}」不存在")
    return mod


def _module_table(scope: str) -> str:
    if scope == "asset":
        return "assets"
    if scope == "gmp":
        return "gmp_assets"
    mod = _require_module(scope)
    return mod["table_name"]


def _count_field_usage(scope: str, key: str) -> Dict[str, Any]:
    q_table = quote_ident(_module_table(scope))
    if key.startswith("cf:"):
        cf_key = key[3:]
        rows = query_all(f"SELECT asset_tag, custom_fields_json FROM {q_table} WHERE custom_fields_json IS NOT NULL AND custom_fields_json <> ''")
        tags: List[str] = []
        cnt = 0
        for r in rows:
            try:
                cf = json.loads(r["custom_fields_json"] or "{}")
            except Exception:
                cf = {}
            val = cf.get(cf_key)
            if val is not None and str(val).strip() != "":
                cnt += 1
                if len(tags) < 5:
                    tags.append(r["asset_tag"])
        return {"count": cnt, "sample_tags": tags}
    if scope not in ("asset", "gmp"):
        return {"count": 0, "sample_tags": []}
    if key == "brand_model" and scope == "asset":
        cond = "(TRIM(COALESCE(brand,'')) <> '' OR TRIM(COALESCE(model,'')) <> '')"
    else:
        allowed_cols = set(WRITABLE_FIELDS) if scope == "gmp" else set(ASSET_LABELS.keys())
        if key not in allowed_cols:
            return {"count": 0, "sample_tags": []}
        cond = f"TRIM(COALESCE({quote_ident(key)}, '')) <> ''"
    cnt_row = query_one(f"SELECT COUNT(*) AS cnt FROM {q_table} WHERE {cond}")
    cnt = int((cnt_row or {}).get("cnt") or 0)
    tags = []
    if cnt > 0:
        sample_rows = query_all(f"SELECT asset_tag FROM {q_table} WHERE {cond} LIMIT 5")
        tags = [r["asset_tag"] for r in sample_rows]
    return {"count": cnt, "sample_tags": tags}


def _default_layout_items(scope: str) -> List[Dict[str, Any]]:
    if scope == "gmp":
        base = []
        for col, label in active_gmp_fields():
            ft, opts = GMP_DEFAULT_TYPES.get(col, ("text", []))
            kpi = GMP_DEFAULT_KPI.get(col)
            base.append({
                "key": col,
                "label": label,
                "group": GMP_DEFAULT_GROUPS.get(col, "其他信息"),
                "is_custom": False,
                "visible": True,
                "locked": False,
                "field_type": ft,
                "options": opts,
                "kpi_pin": bool(kpi[0]) if kpi else False,
                "kpi_match": kpi[1] if kpi else "是",
                "kpi_color": kpi[2] if kpi else "blue",
                "kpi_label": kpi[3] if kpi else "",
            })
    elif scope == "asset":
        existing_asset_cols = set(existing_columns("assets"))
        all_asset = [
            {"key": "asset_tag", "label": "固资号", "group": "基础信息", "is_custom": False, "visible": True, "locked": True, "lock_role": "anchor", "field_type": "text", "options": [], "categories": []},
            {"key": "serial_number", "label": "序列号(SN)", "group": "基础信息", "is_custom": False, "visible": True, "locked": True, "lock_role": "anchor", "field_type": "text", "options": [], "categories": []},
            {"key": "name", "label": "资产名称", "group": "基础信息", "is_custom": False, "visible": True, "locked": False, "lock_role": "", "field_type": "text", "options": [], "categories": []},
            {"key": "category", "label": "分类", "group": "基础信息", "is_custom": False, "visible": True, "locked": False, "lock_role": "", "field_type": "select", "options": ["笔记本", "台式机", "显示器", "外设", "网络设备", "服务器", "其他"], "categories": []},
            {"key": "brand", "label": "品牌", "group": "基础信息", "is_custom": False, "visible": True, "locked": False, "lock_role": "", "field_type": "select", "options": ["Lenovo", "Dell", "HP", "Apple", "华为", "华硕", "微软", "思科", "H3C", "其他"], "categories": []},
            {"key": "model", "label": "型号", "group": "基础信息", "is_custom": False, "visible": True, "locked": False, "lock_role": "", "field_type": "text", "options": [], "categories": []},
            {"key": "status", "label": "状态", "group": "基础信息", "is_custom": False, "visible": True, "locked": True, "lock_role": "engine", "field_type": "select", "options": ["在库", "已领用", "借用中", "维修中", "已报废"], "categories": []},
            {"key": "employee_name", "label": "领用人", "group": "归属与位置", "is_custom": False, "visible": True, "locked": True, "lock_role": "engine", "field_type": "text", "options": [], "categories": []},
            {"key": "department", "label": "所属部门", "group": "归属与位置", "is_custom": False, "visible": True, "locked": False, "lock_role": "", "field_type": "select", "options": ["IT部", "研发部", "生产部", "质量部", "行政部", "财务部"], "categories": []},
            {"key": "location", "label": "存放位置", "group": "归属与位置", "is_custom": False, "visible": True, "locked": False, "lock_role": "", "field_type": "select", "options": ["IT 仓库", "办公区", "机房", "实验室"], "categories": []},
            {"key": "purchase_date", "label": "采购日期", "group": "采购与维保", "is_custom": False, "visible": False, "locked": False, "lock_role": "", "field_type": "date", "options": [], "categories": []},
            {"key": "purchase_cost", "label": "采购金额", "group": "采购与维保", "is_custom": False, "visible": False, "locked": False, "lock_role": "", "field_type": "number", "options": [], "categories": []},
            {"key": "warranty_months", "label": "保修(月)", "group": "采购与维保", "is_custom": False, "visible": False, "locked": False, "lock_role": "", "field_type": "number", "options": [], "categories": []},
            {"key": "specs", "label": "配置规格", "group": "配置与备注", "is_custom": False, "visible": True, "locked": False, "lock_role": "", "field_type": "text", "options": [], "categories": []},
            {"key": "notes", "label": "备注", "group": "配置与备注", "is_custom": False, "visible": True, "locked": False, "lock_role": "", "field_type": "textarea", "options": [], "categories": []},
        ]
        base = [x for x in all_asset if x["key"] in existing_asset_cols]
    else:
        base = [
            {"key": "asset_tag", "label": "固资号 / 编号", "group": "核心锚点", "is_custom": False, "visible": True, "locked": True, "lock_role": "anchor", "field_type": "text", "options": [], "categories": []},
            {"key": "serial_number", "label": "序列号 (SN)", "group": "核心锚点", "is_custom": False, "visible": True, "locked": True, "lock_role": "anchor", "field_type": "text", "options": [], "categories": []},
        ]
    for d in _get_cf_defs(scope):
        base.append({
            "key": f"cf:{d['field_key']}",
            "field_key": d["field_key"],
            "cf_id": d["id"],
            "label": d["label"],
            "group": "其他信息" if scope not in ("asset", "gmp") else "自定义扩展",
            "is_custom": True,
            "visible": True,
            "locked": False,
            "lock_role": "",
            "field_type": d["field_type"],
            "options": d["options"],
            "categories": d.get("categories") or [],
        })
    return base
