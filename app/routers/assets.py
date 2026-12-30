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

@router.get("/api/stats")
async def stats(_: Dict[str, Any] = Depends(get_current_user)):
    data = get_overview_stats()
    data["gmp"] = get_gmp_stats()
    return data


@router.get("/api/assets")
async def list_assets(
    q: str = Query(default=""),
    status: str = Query(default=""),
    category: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=5, le=200),
    _: Dict[str, Any] = Depends(get_current_user),
):
    conds: List[str] = []
    params: List[Any] = []
    if q.strip():
        like = f"%{q.strip()}%"
        conds.append("(asset_tag LIKE %s OR serial_number LIKE %s OR name LIKE %s OR model LIKE %s OR employee_name LIKE %s OR department LIKE %s OR location LIKE %s)")
        params.extend([like] * 7)
    if status.strip():
        conds.append("status=%s")
        params.append(status.strip())
    if category.strip():
        conds.append("category=%s")
        params.append(category.strip())
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    total_row = query_one(f"SELECT COUNT(*) AS cnt FROM assets {where}", tuple(params) if params else None)
    total = int((total_row or {}).get("cnt") or 0)
    offset = (page - 1) * page_size
    rows = query_all(
        f"SELECT * FROM assets {where} ORDER BY id DESC LIMIT %s OFFSET %s",
        tuple(params + [page_size, offset]),
    )
    for r in rows:
        _attach_custom_fields(r)
    return {"total": total, "page": page, "page_size": page_size, "items": rows}


@router.post("/api/assets")
async def create_asset(body: AssetBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    tag = body.asset_tag.strip()
    if not tag:
        raise HTTPException(status_code=400, detail="固资号不能为空")
    if query_one("SELECT id FROM assets WHERE asset_tag=%s", (tag,)):
        raise HTTPException(status_code=400, detail=f"固资号 {tag} 已存在")
    p_date = body.purchase_date.strip()[:10] if body.purchase_date else None
    cf_json = json.dumps(body.custom_fields or {}, ensure_ascii=False)
    aid = execute(
        """
        INSERT INTO assets (asset_tag, serial_number, name, category, brand, model, status, employee_name, department, location, purchase_date, purchase_cost, warranty_months, specs, notes, custom_fields_json, updated_by)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (tag, body.serial_number.strip(), body.name.strip() or body.model.strip() or tag, body.category.strip(), body.brand.strip(), body.model.strip(), body.status.strip(), body.employee_name.strip(), body.department.strip(), body.location.strip(), p_date or None, body.purchase_cost, body.warranty_months, body.specs.strip(), body.notes.strip(), cf_json, user["username"]),
    )
    write_log(aid, tag, "入库", user["username"], body.employee_name.strip(), after_obj=body.model_dump(), scope="asset")
    return _attach_custom_fields(query_one("SELECT * FROM assets WHERE id=%s", (aid,)))


@router.put("/api/assets/{asset_id}")
async def update_asset(asset_id: int, body: AssetBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    old = _attach_custom_fields(query_one("SELECT * FROM assets WHERE id=%s", (asset_id,)))
    if not old:
        raise HTTPException(status_code=404, detail="资产不存在")
    tag = body.asset_tag.strip()
    dup = query_one("SELECT id FROM assets WHERE asset_tag=%s AND id<>%s", (tag, asset_id))
    if dup:
        raise HTTPException(status_code=400, detail=f"固资号 {tag} 已被其他资产使用")
    p_date = body.purchase_date.strip()[:10] if body.purchase_date else None
    cf_json = json.dumps(body.custom_fields or {}, ensure_ascii=False)
    execute(
        """
        UPDATE assets SET
            asset_tag=%s, serial_number=%s, name=%s, category=%s, brand=%s, model=%s,
            status=%s, employee_name=%s, department=%s, location=%s,
            purchase_date=%s, purchase_cost=%s, warranty_months=%s, specs=%s, notes=%s, custom_fields_json=%s, updated_by=%s
        WHERE id=%s
        """,
        (tag, body.serial_number.strip(), body.name.strip() or body.model.strip() or tag, body.category.strip(), body.brand.strip(), body.model.strip(), body.status.strip(), body.employee_name.strip(), body.department.strip(), body.location.strip(), p_date or None, body.purchase_cost, body.warranty_months, body.specs.strip(), body.notes.strip(), cf_json, user["username"], asset_id),
    )
    after = body.model_dump()
    changes = compute_diff(old, after, _merged_labels("asset"))
    write_log(asset_id, tag, "编辑", user["username"], body.employee_name.strip(), before_obj=old, after_obj=after, scope="asset", changes=changes)
    return _attach_custom_fields(query_one("SELECT * FROM assets WHERE id=%s", (asset_id,)))


@router.delete("/api/assets/{asset_id}")
async def delete_asset(asset_id: int, user: Dict[str, Any] = Depends(require_roles("admin"))):
    old = query_one("SELECT * FROM assets WHERE id=%s", (asset_id,))
    if not old:
        raise HTTPException(status_code=404, detail="资产不存在")
    execute("DELETE FROM assets WHERE id=%s", (asset_id,))
    write_log(asset_id, old["asset_tag"], "删除", user["username"], old.get("employee_name", ""), before_obj=old, scope="asset")
    return {"ok": True}


@router.post("/api/assets/batch-delete")
async def batch_delete_assets(body: BatchDeleteBody, user: Dict[str, Any] = Depends(require_roles("admin"))):
    deleted = 0
    for asset_id in body.ids:
        old = query_one("SELECT * FROM assets WHERE id=%s", (asset_id,))
        if not old:
            continue
        execute("DELETE FROM assets WHERE id=%s", (asset_id,))
        write_log(asset_id, old["asset_tag"], "删除", user["username"], old.get("employee_name", ""), before_obj=old, scope="asset", note="批量勾选删除")
        deleted += 1
    return {"ok": True, "deleted": deleted}


@router.post("/api/assets/{asset_id}/checkout")
async def checkout_asset(asset_id: int, body: CheckoutBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    row = query_one("SELECT * FROM assets WHERE id=%s", (asset_id,))
    if not row:
        raise HTTPException(status_code=404, detail="资产不存在")
    if row.get("status") != "在库":
        raise HTTPException(status_code=400, detail=f"当前资产状态为「{row.get('status')}」，仅「在库」设备可领用")
    emp = body.employee_name.strip()
    if not emp:
        raise HTTPException(status_code=400, detail="领用人不能为空")
    dept = body.department.strip() or row.get("department", "")
    execute(
        "UPDATE assets SET status='已领用', employee_name=%s, department=%s, last_checkout_at=NOW(), updated_by=%s WHERE id=%s",
        (emp, dept, user["username"], asset_id),
    )
    write_log(asset_id, row["asset_tag"], "领用", user["username"], emp, note=body.note)
    return query_one("SELECT * FROM assets WHERE id=%s", (asset_id,))


@router.post("/api/assets/{asset_id}/checkin")
async def checkin_asset(asset_id: int, body: CheckinBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    row = query_one("SELECT * FROM assets WHERE id=%s", (asset_id,))
    if not row:
        raise HTTPException(status_code=404, detail="资产不存在")
    loc = body.location.strip() or row.get("location", "")
    status = body.status.strip() or "在库"
    execute(
        "UPDATE assets SET status=%s, employee_id=NULL, employee_name='', location=%s, last_checkin_at=NOW(), updated_by=%s WHERE id=%s",
        (status, loc, user["username"], asset_id),
    )
    # Keep open loan records in sync when returning from asset ledger
    try:
        execute(
            "UPDATE loan_records SET status='已归还', actual_return_at=NOW() WHERE asset_tag=%s AND status='借用中'",
            (row["asset_tag"],),
        )
    except Exception:
        pass
    write_log(asset_id, row["asset_tag"], "归还", user["username"], row.get("employee_name", ""), note=body.note)
    return query_one("SELECT * FROM assets WHERE id=%s", (asset_id,))


@router.get("/api/employees")
async def list_employees(q: str = Query(default=""), _: Dict[str, Any] = Depends(get_current_user)):
    if q.strip():
        like = f"%{q.strip()}%"
        return query_all("SELECT * FROM employees WHERE name LIKE %s OR employee_no LIKE %s OR department LIKE %s ORDER BY id DESC LIMIT 200", (like, like, like))
    return query_all("SELECT * FROM employees ORDER BY id DESC LIMIT 200")


@router.post("/api/employees")
async def create_employee(body: EmployeeBody, _: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    emp_no = body.employee_no.strip() if body.employee_no else None
    eid = execute(
        "INSERT INTO employees (employee_no, name, department, email, phone, status) VALUES (%s, %s, %s, %s, %s, %s)",
        (emp_no or None, body.name.strip(), body.department.strip(), body.email.strip(), body.phone.strip(), body.status.strip()),
    )
    return query_one("SELECT * FROM employees WHERE id=%s", (eid,))


@router.delete("/api/employees/{emp_id}")
async def delete_employee(emp_id: int, _: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    execute("DELETE FROM employees WHERE id=%s", (emp_id,))
    return {"ok": True}


@router.get("/api/logs")
async def list_logs(
    q: str = Query(default=""),
    scope: str = Query(default=""),
    action: str = Query(default=""),
    asset_tag: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=5, le=200),
    _: Dict[str, Any] = Depends(get_current_user),
):
    conds: List[str] = []
    params: List[Any] = []
    if scope.strip():
        conds.append("scope=%s")
        params.append(scope.strip())
    if action.strip():
        conds.append("action=%s")
        params.append(action.strip())
    if asset_tag.strip():
        conds.append("asset_tag=%s")
        params.append(asset_tag.strip())
    if q.strip():
        like = f"%{q.strip()}%"
        conds.append("(asset_tag LIKE %s OR operator LIKE %s OR target_employee LIKE %s OR note LIKE %s)")
        params.extend([like] * 4)
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    total_row = query_one(f"SELECT COUNT(*) AS cnt FROM asset_logs {where}", tuple(params) if params else None)
    total = int((total_row or {}).get("cnt") or 0)
    offset = (page - 1) * page_size
    rows = query_all(
        f"SELECT * FROM asset_logs {where} ORDER BY id DESC LIMIT %s OFFSET %s",
        tuple(params + [page_size, offset]),
    )
    for r in rows:
        if r.get("changes_json"):
            try:
                r["changes"] = json.loads(r["changes_json"])
            except Exception:
                r["changes"] = []
        else:
            r["changes"] = []
    return {"total": total, "page": page, "page_size": page_size, "items": rows}
