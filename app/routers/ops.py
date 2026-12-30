import io
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from app.ai import execute_pending_action, run_chat, test_llm
from app.auth import (
    COOKIE_NAME, ROLE_LABELS, SESSION_TTL, create_session_token,
    get_current_user, hash_password, login_limiter, require_roles, verify_password,
)
from app.config import (
    BRAND_DIR, REPORTS_DIR, load_ai_config, load_brand_config, load_layouts, load_ldap_config,
    mask_ai_config, mask_ldap_config, save_ai_config, save_brand_config, save_layouts, save_ldap_config,
)
from app.db import compute_diff, execute, query_all, query_one, quote_ident, write_log
from app.gmp_reports import (
    GMP_FIELD_DEFS, WRITABLE_FIELDS, active_gmp_fields, existing_columns,
    export_gmp_excel, generate_gmp_template, get_gmp_stats, import_gmp_file,
)
from app.ldap_auth import authenticate_ldap, sync_ldap_employees, test_ldap_connection
from app.reports import generate_import_template, generate_report, get_overview_stats, import_assets_file
from app.schemas import *
from app.services import (
    ASSET_LABELS, GMP_LABELS, _attach_custom_fields, _brand_response, _count_field_usage,
    _default_layout_items, _get_cf_defs, _get_module, _merged_labels, _module_table, _require_module,
)

router = APIRouter()

@router.get("/api/maintenance")
async def list_maintenance(
    q: str = Query(default=""),
    status: str = Query(default=""),
    _: Dict[str, Any] = Depends(get_current_user),
):
    conds: List[str] = []
    params: List[Any] = []
    if q.strip():
        like = f"%{q.strip()}%"
        conds.append("(asset_tag LIKE %s OR issue_desc LIKE %s OR vendor LIKE %s OR reported_by LIKE %s)")
        params.extend([like] * 4)
    if status.strip():
        conds.append("status=%s")
        params.append(status.strip())
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    rows = query_all(
        f"SELECT * FROM maintenance_tickets {where} ORDER BY id DESC LIMIT 300",
        tuple(params) if params else None,
    )
    sum_row = query_one(
        """
        SELECT
            SUM(CASE WHEN status='待处理' THEN 1 ELSE 0 END) AS pending_cnt,
            SUM(CASE WHEN status='维修中' THEN 1 ELSE 0 END) AS active_cnt,
            SUM(CASE WHEN status='已完成' THEN 1 ELSE 0 END) AS done_cnt,
            COALESCE(SUM(cost), 0) AS total_cost
        FROM maintenance_tickets
        """
    ) or {}
    return {
        "items": rows,
        "stats": {
            "pending": int(sum_row.get("pending_cnt") or 0),
            "active": int(sum_row.get("active_cnt") or 0),
            "done": int(sum_row.get("done_cnt") or 0),
            "total_cost": round(float(sum_row.get("total_cost") or 0), 2),
        },
    }


@router.post("/api/maintenance")
async def create_maintenance(body: MaintenanceBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    tag = body.asset_tag.strip()
    if not tag or not body.issue_desc.strip():
        raise HTTPException(status_code=400, detail="资产编号与故障描述不能为空")
    asset = query_one("SELECT id, status FROM assets WHERE asset_tag=%s", (tag,))
    if not asset:
        raise HTTPException(status_code=404, detail=f"未找到已登记设备「{tag}」，请先在资产台账中入库")
    if asset.get("status") == "已报废":
        raise HTTPException(status_code=400, detail=f"设备「{tag}」已报废，无法登记送修")
    active_mt = query_one(
        "SELECT id FROM maintenance_tickets WHERE asset_tag=%s AND status IN ('待处理','维修中') LIMIT 1",
        (tag,),
    )
    if active_mt:
        raise HTTPException(status_code=400, detail=f"设备「{tag}」已有未完结的维修工单，请勿重复登记")
    mid = execute(
        """
        INSERT INTO maintenance_tickets (asset_tag, issue_desc, vendor, cost, status, reported_by, notes)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (tag, body.issue_desc.strip(), body.vendor.strip(), float(body.cost or 0), body.status.strip() or "维修中", user["username"], body.notes.strip()),
    )
    if body.status.strip() in ("待处理", "维修中"):
        execute("UPDATE assets SET status='维修中', updated_by=%s WHERE id=%s", (user["username"], asset["id"]))
    write_log(mid, tag, "登记维修", user["username"], scope="asset", note=f"{body.issue_desc.strip()}（状态：{body.status.strip()}）")
    return query_one("SELECT * FROM maintenance_tickets WHERE id=%s", (mid,))


@router.put("/api/maintenance/{ticket_id}")
async def update_maintenance(ticket_id: int, body: MaintenanceUpdateBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    old = query_one("SELECT * FROM maintenance_tickets WHERE id=%s", (ticket_id,))
    if not old:
        raise HTTPException(status_code=404, detail="维修记录不存在")
    new_cost = old["cost"] if body.cost is None else float(body.cost)
    new_vendor = old["vendor"] if body.vendor is None else body.vendor.strip()
    new_notes = old["notes"] if body.notes is None else body.notes.strip()
    st = body.status.strip()
    done_sql = ", completed_at=NOW()" if st in ("已完成", "无法修复") else ""
    execute(
        f"UPDATE maintenance_tickets SET status=%s, cost=%s, vendor=%s, notes=%s{done_sql} WHERE id=%s",
        (st, new_cost, new_vendor, new_notes, ticket_id),
    )
    try:
        asset = query_one("SELECT id FROM assets WHERE asset_tag=%s", (old["asset_tag"],))
        if asset:
            if st == "已完成":
                execute("UPDATE assets SET status='在库', updated_by=%s WHERE id=%s", (user["username"], asset["id"]))
            elif st == "无法修复":
                execute("UPDATE assets SET status='已报废', employee_name='', updated_by=%s WHERE id=%s", (user["username"], asset["id"]))
    except Exception:
        pass
    write_log(ticket_id, old["asset_tag"], "维修更新", user["username"], scope="asset", note=f"{old['status']} → {st}（费用 ¥{new_cost:.2f}）")
    return query_one("SELECT * FROM maintenance_tickets WHERE id=%s", (ticket_id,))


@router.delete("/api/maintenance/{ticket_id}")
async def delete_maintenance(ticket_id: int, user: Dict[str, Any] = Depends(require_roles("admin"))):
    old = query_one("SELECT * FROM maintenance_tickets WHERE id=%s", (ticket_id,))
    if not old:
        raise HTTPException(status_code=404, detail="维修记录不存在")
    execute("DELETE FROM maintenance_tickets WHERE id=%s", (ticket_id,))
    if old.get("status") in ("待处理", "维修中"):
        try:
            other = query_one(
                "SELECT id FROM maintenance_tickets WHERE asset_tag=%s AND status IN ('待处理','维修中') LIMIT 1",
                (old["asset_tag"],),
            )
            if not other:
                execute(
                    "UPDATE assets SET status='在库', updated_by=%s WHERE asset_tag=%s AND status='维修中'",
                    (user["username"], old["asset_tag"]),
                )
        except Exception:
            pass
    write_log(ticket_id, old["asset_tag"], "删除维修记录", user["username"], scope="asset", note=old["issue_desc"][:120])
    return {"ok": True}


@router.get("/api/loans")
async def list_loans(
    q: str = Query(default=""),
    status: str = Query(default=""),
    _: Dict[str, Any] = Depends(get_current_user),
):
    conds: List[str] = []
    params: List[Any] = []
    if q.strip():
        like = f"%{q.strip()}%"
        conds.append("(asset_tag LIKE %s OR borrower LIKE %s OR department LIKE %s OR note LIKE %s)")
        params.extend([like] * 4)
    if status.strip():
        conds.append("status=%s")
        params.append(status.strip())
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    rows = query_all(
        f"SELECT * FROM loan_records {where} ORDER BY id DESC LIMIT 300",
        tuple(params) if params else None,
    )
    sum_row = query_one(
        """
        SELECT
            SUM(CASE WHEN status='借用中' THEN 1 ELSE 0 END) AS active_cnt,
            SUM(CASE WHEN status='借用中' AND expected_return_date IS NOT NULL AND expected_return_date < CURDATE() THEN 1 ELSE 0 END) AS overdue_cnt,
            SUM(CASE WHEN status='已归还' THEN 1 ELSE 0 END) AS returned_cnt
        FROM loan_records
        """
    ) or {}
    return {
        "items": rows,
        "stats": {
            "active": int(sum_row.get("active_cnt") or 0),
            "overdue": int(sum_row.get("overdue_cnt") or 0),
            "returned": int(sum_row.get("returned_cnt") or 0),
        },
    }


@router.post("/api/loans")
async def create_loan(body: LoanBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    tag = body.asset_tag.strip()
    borrower = body.borrower.strip()
    if not tag or not borrower:
        raise HTTPException(status_code=400, detail="资产编号与借用人不能为空")
    asset = query_one("SELECT id, status FROM assets WHERE asset_tag=%s", (tag,))
    if not asset:
        raise HTTPException(status_code=404, detail=f"未找到已登记设备「{tag}」，请先在资产台账中入库")
    if asset.get("status") != "在库":
        raise HTTPException(status_code=400, detail=f"设备「{tag}」当前状态为「{asset.get('status')}」，仅「在库」设备可借出")
    active_loan = query_one("SELECT id FROM loan_records WHERE asset_tag=%s AND status='借用中' LIMIT 1", (tag,))
    if active_loan:
        raise HTTPException(status_code=400, detail=f"设备「{tag}」正在借用中，请勿重复借出")
    due = body.expected_return_date.strip()[:10] if body.expected_return_date else None
    lid = execute(
        """
        INSERT INTO loan_records (asset_tag, borrower, department, expected_return_date, status, operator, note)
        VALUES (%s, %s, %s, %s, '借用中', %s, %s)
        """,
        (tag, borrower, body.department.strip(), due or None, user["username"], body.note.strip()),
    )
    execute(
        "UPDATE assets SET status='借用中', employee_name=%s, department=%s, last_checkout_at=NOW(), updated_by=%s WHERE id=%s",
        (borrower, body.department.strip(), user["username"], asset["id"]),
    )
    write_log(lid, tag, "借用登记", user["username"], borrower, scope="asset", note=f"预计归还：{due or '未设定'} {body.note.strip()}".strip())
    return query_one("SELECT * FROM loan_records WHERE id=%s", (lid,))


@router.post("/api/loans/{loan_id}/return")
async def return_loan(loan_id: int, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    old = query_one("SELECT * FROM loan_records WHERE id=%s", (loan_id,))
    if not old:
        raise HTTPException(status_code=404, detail="借用记录不存在")
    if old.get("status") == "已归还":
        return old
    execute("UPDATE loan_records SET status='已归还', actual_return_at=NOW() WHERE id=%s", (loan_id,))
    try:
        asset = query_one("SELECT id FROM assets WHERE asset_tag=%s", (old["asset_tag"],))
        if asset:
            execute("UPDATE assets SET status='在库', employee_name='', last_checkin_at=NOW(), updated_by=%s WHERE id=%s", (user["username"], asset["id"]))
    except Exception:
        pass
    write_log(loan_id, old["asset_tag"], "借用归还", user["username"], old["borrower"], scope="asset", note="已归还入库")
    return query_one("SELECT * FROM loan_records WHERE id=%s", (loan_id,))


@router.delete("/api/loans/{loan_id}")
async def delete_loan(loan_id: int, user: Dict[str, Any] = Depends(require_roles("admin"))):
    old = query_one("SELECT * FROM loan_records WHERE id=%s", (loan_id,))
    if not old:
        raise HTTPException(status_code=404, detail="借用记录不存在")
    execute("DELETE FROM loan_records WHERE id=%s", (loan_id,))
    if old.get("status") == "借用中":
        try:
            other = query_one("SELECT id FROM loan_records WHERE asset_tag=%s AND status='借用中' LIMIT 1", (old["asset_tag"],))
            if not other:
                execute(
                    "UPDATE assets SET status='在库', employee_name='', updated_by=%s WHERE asset_tag=%s AND status IN ('借用中','已领用')",
                    (user["username"], old["asset_tag"]),
                )
        except Exception:
            pass
    write_log(loan_id, old["asset_tag"], "删除借用记录", user["username"], old["borrower"], scope="asset")
    return {"ok": True}


@router.get("/api/recycle")
async def list_recycle(_: Dict[str, Any] = Depends(get_current_user)):
    from app.reports import _table_exists
    if not _table_exists("assets"):
        return {"items": [], "count": 0}
    rows = query_all("SELECT * FROM assets WHERE status='待回收' ORDER BY updated_at DESC, id DESC LIMIT 300")
    return {"items": rows, "count": len(rows)}


@router.post("/api/recycle/{asset_id}/recover")
async def recover_recycle(asset_id: int, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    old = query_one("SELECT * FROM assets WHERE id=%s", (asset_id,))
    if not old:
        raise HTTPException(status_code=404, detail="资产不存在")
    if old.get("status") == "在库":
        return {"ok": True, "already": True}
    execute("UPDATE assets SET status='在库', employee_name='', last_checkin_at=NOW(), updated_by=%s WHERE id=%s", (user["username"], asset_id))
    write_log(asset_id, old["asset_tag"], "回收至在库", user["username"], old.get("employee_name", ""), scope="asset", note="从待回收池恢复在库")
    return {"ok": True}


@router.post("/api/recycle/{asset_id}/scrap")
async def scrap_recycle(asset_id: int, user: Dict[str, Any] = Depends(require_roles("admin"))):
    old = query_one("SELECT * FROM assets WHERE id=%s", (asset_id,))
    if not old:
        raise HTTPException(status_code=404, detail="资产不存在")
    execute("UPDATE assets SET status='已报废', employee_name='', updated_by=%s WHERE id=%s", (user["username"], asset_id))
    try:
        execute("UPDATE loan_records SET status='已归还', actual_return_at=NOW() WHERE asset_tag=%s AND status='借用中'", (old["asset_tag"],))
    except Exception:
        pass
    write_log(asset_id, old["asset_tag"], "转为报废", user["username"], old.get("employee_name", ""), scope="asset", note="资产标记为已报废")
    return {"ok": True}
