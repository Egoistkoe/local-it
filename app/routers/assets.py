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
from app.db import compute_diff, execute, query_all, query_one, quote_ident, transaction, write_log
from app.gmp_reports import existing_columns, get_gmp_stats
from app.reports import get_overview_stats
from app.schemas import AssetBody, BatchDeleteBody, CheckinBody, CheckoutBody, EmployeeBody
from app.services import (
    _attach_custom_fields, _get_module, _merged_labels, active_asset_columns,
    op_checkin_asset, op_checkout_asset, op_delete_asset, resolve_master_asset,
    validate_asset_status_transition, validate_iso_date,
)

router = APIRouter()

@router.get("/api/stats")
def stats(_: Dict[str, Any] = Depends(get_current_user)):
    data = get_overview_stats()
    gmp_enabled = bool(_get_module("gmp")) and bool(existing_columns("gmp_assets"))
    data["gmp_enabled"] = gmp_enabled
    data["has_department"] = "department" in set(existing_columns("assets"))
    data["gmp"] = get_gmp_stats() if gmp_enabled else {
        "total": 0,
        "gmp_count": 0,
        "vendor_count": 0,
        "usb_enabled_count": 0,
        "has_local_admin_count": 0,
        "anti_delete_count": 0,
        "by_sccm": [],
        "by_department": [],
    }
    ledger_summary: List[Dict[str, Any]] = []
    for mod in query_all("SELECT module_key, name, color, table_name FROM ledger_modules WHERE module_key<>'asset' AND visible=1 ORDER BY sort_order ASC, id ASC"):
        cnt = 0
        try:
            c_row = query_one(f"SELECT COUNT(*) AS cnt FROM {quote_ident(mod['table_name'])}")
            cnt = int((c_row or {}).get("cnt") or 0)
        except Exception:
            cnt = 0
        ledger_summary.append({
            "module_key": mod["module_key"],
            "name": mod["name"],
            "color": mod.get("color") or "#38bdf8",
            "count": cnt,
            "route": "/gmp" if mod["module_key"] == "gmp" else f"/ledger/{mod['module_key']}",
        })
    data["ledger_summary"] = ledger_summary
    return data


@router.get("/api/assets/lookup")
def lookup_asset(
    asset_tag: str = Query(default=""),
    serial_number: str = Query(default=""),
    q: str = Query(default=""),
    _: Dict[str, Any] = Depends(get_current_user),
):
    matched = resolve_master_asset(asset_tag=asset_tag, serial_number=serial_number, q=q)
    return {"found": bool(matched), "asset": matched}


@router.get("/api/assets/model-presets")
def asset_model_presets(_: Dict[str, Any] = Depends(get_current_user)):
    """Return distinct recent model/brand/category profiles for 1-click clone entry."""
    cols = set(existing_columns("assets"))
    rows = query_all("SELECT * FROM assets ORDER BY id DESC LIMIT 200")
    seen = set()
    presets: List[Dict[str, Any]] = []
    for r in rows:
        _attach_custom_fields(r)
        model = str(r.get("model") or "").strip() if "model" in cols else ""
        name = str(r.get("name") or "").strip() if "name" in cols else ""
        brand = str(r.get("brand") or "").strip() if "brand" in cols else ""
        category = str(r.get("category") or "").strip() if "category" in cols else ""
        key_tuple = (category.lower(), brand.lower(), (model or name).lower())
        if not any(key_tuple) or key_tuple in seen:
            continue
        seen.add(key_tuple)
        preset: Dict[str, Any] = {
            "label": " · ".join([x for x in [brand, model or name, category] if x]) or r.get("asset_tag", ""),
            "sample_tag": r.get("asset_tag", ""),
            "custom_fields": r.get("custom_fields") or {},
        }
        for col in ("name", "category", "brand", "model", "department", "location", "purchase_date", "purchase_cost", "warranty_months", "specs", "notes"):
            if col in cols:
                v = r.get(col)
                if col == "purchase_date" and v is not None:
                    v = str(v)[:10]
                preset[col] = v if v is not None else ""
        presets.append(preset)
        if len(presets) >= 40:
            break
    return presets


@router.get("/api/assets")
def list_assets(
    q: str = Query(default=""),
    status: str = Query(default=""),
    category: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=5, le=200),
    _: Dict[str, Any] = Depends(get_current_user),
):
    cols = set(existing_columns("assets"))
    conds: List[str] = []
    params: List[Any] = []
    if q.strip():
        like = f"%{q.strip()}%"
        search_cols = [c for c in ("asset_tag", "serial_number", "name", "brand", "model", "employee_name", "department", "location", "specs", "custom_fields_json") if c in cols]
        if search_cols:
            conds.append("(" + " OR ".join(f"{quote_ident(c)} LIKE %s" for c in search_cols) + ")")
            params.extend([like] * len(search_cols))
    if status.strip() and "status" in cols:
        conds.append("status=%s")
        params.append(status.strip())
    if category.strip() and "category" in cols:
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


def _asset_column_values(body: AssetBody, tag: str) -> Dict[str, Any]:
    p_date = validate_iso_date(body.purchase_date, "采购日期")
    return {
        "asset_tag": tag,
        "serial_number": body.serial_number.strip(),
        "name": body.name.strip() or body.model.strip() or tag,
        "category": body.category.strip(),
        "brand": body.brand.strip(),
        "model": body.model.strip(),
        "status": body.status.strip() or "在库",
        "employee_name": body.employee_name.strip(),
        "department": body.department.strip(),
        "location": body.location.strip(),
        "purchase_date": p_date,
        "purchase_cost": body.purchase_cost,
        "warranty_months": body.warranty_months,
        "specs": body.specs.strip(),
        "notes": body.notes.strip(),
    }


@router.post("/api/assets")
def create_asset(body: AssetBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    tag = body.asset_tag.strip()
    if not tag:
        raise HTTPException(status_code=400, detail="固资号不能为空")
    cf_json = json.dumps(body.custom_fields or {}, ensure_ascii=False)
    active_cols = active_asset_columns()
    val_map = _asset_column_values(body, tag)
    if val_map["status"] in ("借用中", "维修中"):
        raise HTTPException(status_code=400, detail="新建资产请先入库为「在库」，再通过借用/维修流程流转")
    insert_cols = active_cols + ["custom_fields_json", "updated_by"]
    insert_vals = [val_map[c] for c in active_cols] + [cf_json, user["username"]]
    col_sql = ", ".join(quote_ident(c) for c in insert_cols)
    ph_sql = ", ".join(["%s"] * len(insert_cols))
    with transaction() as cur:
        cur.execute("SELECT id FROM assets WHERE asset_tag=%s", (tag,))
        if cur.fetchone():
            raise HTTPException(status_code=400, detail=f"固资号 {tag} 已存在")
        cur.execute(f"INSERT INTO assets ({col_sql}) VALUES ({ph_sql})", tuple(insert_vals))
        aid = cur.lastrowid
        write_log(aid, tag, "入库", user["username"], body.employee_name.strip(), after_obj=body.model_dump(), scope="asset", cur=cur)
        cur.execute("SELECT * FROM assets WHERE id=%s", (aid,))
        return _attach_custom_fields(cur.fetchone())


@router.put("/api/assets/{asset_id}")
def update_asset(asset_id: int, body: AssetBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    tag = body.asset_tag.strip()
    if not tag:
        raise HTTPException(status_code=400, detail="固资号不能为空")
    cf_json = json.dumps(body.custom_fields or {}, ensure_ascii=False)
    active_cols = active_asset_columns()
    val_map = _asset_column_values(body, tag)
    labels = _merged_labels("asset")
    with transaction() as cur:
        cur.execute("SELECT * FROM assets WHERE id=%s FOR UPDATE", (asset_id,))
        old = _attach_custom_fields(cur.fetchone())
        if not old:
            raise HTTPException(status_code=404, detail="资产不存在")
        cur.execute("SELECT id FROM assets WHERE asset_tag=%s AND id<>%s", (tag, asset_id))
        if cur.fetchone():
            raise HTTPException(status_code=400, detail=f"固资号 {tag} 已被其他资产使用")
        val_map["status"] = validate_asset_status_transition(cur, old, val_map["status"])
        if val_map["status"] in ("在库", "已报废"):
            val_map["employee_name"] = ""
        set_cols = active_cols + ["custom_fields_json", "updated_by"]
        set_sql = ", ".join(f"{quote_ident(c)}=%s" for c in set_cols)
        if val_map["status"] in ("在库", "已报废"):
            set_sql += ", employee_id=NULL"
        set_vals = [val_map[c] for c in active_cols] + [cf_json, user["username"], asset_id]
        cur.execute(f"UPDATE assets SET {set_sql} WHERE id=%s", tuple(set_vals))
        after = body.model_dump()
        after["status"] = val_map["status"]
        after["employee_name"] = val_map["employee_name"]
        changes = compute_diff(old, after, labels)
        write_log(asset_id, tag, "编辑", user["username"], val_map["employee_name"], before_obj=old, after_obj=after, scope="asset", changes=changes, cur=cur)
        cur.execute("SELECT * FROM assets WHERE id=%s", (asset_id,))
        return _attach_custom_fields(cur.fetchone())


@router.delete("/api/assets/{asset_id}")
def delete_asset(asset_id: int, user: Dict[str, Any] = Depends(require_roles("admin"))):
    if not op_delete_asset(asset_id, user["username"]):
        raise HTTPException(status_code=404, detail="资产不存在")
    return {"ok": True}


@router.post("/api/assets/batch-delete")
def batch_delete_assets(body: BatchDeleteBody, user: Dict[str, Any] = Depends(require_roles("admin"))):
    deleted = 0
    for asset_id in body.ids:
        if op_delete_asset(asset_id, user["username"], note="批量勾选删除"):
            deleted += 1
    return {"ok": True, "deleted": deleted}


@router.post("/api/assets/{asset_id}/checkout")
def checkout_asset(asset_id: int, body: CheckoutBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    return op_checkout_asset(asset_id, body.employee_name, body.department, body.note, user["username"])


@router.post("/api/assets/{asset_id}/checkin")
def checkin_asset(asset_id: int, body: CheckinBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    return op_checkin_asset(asset_id, body.location, body.status, body.note, user["username"])


@router.get("/api/employees")
def list_employees(q: str = Query(default=""), _: Dict[str, Any] = Depends(get_current_user)):
    if q.strip():
        like = f"%{q.strip()}%"
        return query_all("SELECT * FROM employees WHERE name LIKE %s OR employee_no LIKE %s OR department LIKE %s ORDER BY id DESC LIMIT 200", (like, like, like))
    return query_all("SELECT * FROM employees ORDER BY id DESC LIMIT 200")


@router.post("/api/employees")
def create_employee(body: EmployeeBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    import pymysql

    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="员工姓名不能为空")
    emp_no = body.employee_no.strip() if body.employee_no else None
    emp_no = emp_no or None
    if emp_no and query_one("SELECT id FROM employees WHERE employee_no=%s", (emp_no,)):
        raise HTTPException(status_code=400, detail=f"工号「{emp_no}」已存在，请勿重复添加")
    try:
        eid = execute(
            "INSERT INTO employees (employee_no, name, department, email, phone, status) VALUES (%s, %s, %s, %s, %s, %s)",
            (emp_no, name, body.department.strip(), body.email.strip(), body.phone.strip(), body.status.strip() or "在职"),
        )
    except pymysql.IntegrityError:
        raise HTTPException(status_code=400, detail=f"工号「{emp_no}」已存在，请勿重复添加")
    write_log(eid, emp_no or name, "新增员工", user["username"], name, scope="system", note=f"部门：{body.department.strip() or '—'}")
    return query_one("SELECT * FROM employees WHERE id=%s", (eid,))


@router.delete("/api/employees/{emp_id}")
def delete_employee(emp_id: int, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    old = query_one("SELECT * FROM employees WHERE id=%s", (emp_id,))
    if not old:
        raise HTTPException(status_code=404, detail="员工记录不存在")
    execute("DELETE FROM employees WHERE id=%s", (emp_id,))
    write_log(
        emp_id,
        old.get("employee_no") or old.get("name") or str(emp_id),
        "删除员工",
        user["username"],
        old.get("name", ""),
        before_obj=old,
        scope="system",
        note=f"删除员工：{old.get('name', '')}（{old.get('department') or '无部门'}）",
    )
    return {"ok": True}


@router.get("/api/logs")
def list_logs(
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
