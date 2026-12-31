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
    ASSET_LABELS, GMP_LABELS, _attach_asset_anchors, _attach_custom_fields, _brand_response, _count_field_usage,
    _default_layout_items, _get_cf_defs, _get_module, _merged_labels, _module_table, _require_module,
)

router = APIRouter()


def _require_gmp_enabled() -> None:
    if not _get_module("gmp") or not existing_columns("gmp_assets"):
        raise HTTPException(status_code=404, detail="GMP 台账模块未启用或已被删除")


@router.get("/api/gmp/stats")
def api_gmp_stats(_: Dict[str, Any] = Depends(get_current_user)):
    enabled = bool(_get_module("gmp")) and bool(existing_columns("gmp_assets"))
    out = get_gmp_stats() if enabled else {
        "total": 0, "gmp_count": 0, "vendor_count": 0, "usb_enabled_count": 0,
        "has_local_admin_count": 0, "anti_delete_count": 0, "by_sccm": [], "by_department": [],
    }
    out["enabled"] = enabled
    return out


@router.get("/api/gmp")
def list_gmp(
    q: str = Query(default=""),
    is_gmp: str = Query(default=""),
    is_vendor_pc: str = Query(default=""),
    has_usb_permission: str = Query(default=""),
    sccm_status: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=5, le=200),
    _: Dict[str, Any] = Depends(get_current_user),
):
    _require_gmp_enabled()
    conds: List[str] = []
    params: List[Any] = []
    existing_cols = set(existing_columns("gmp_assets"))
    if q.strip():
        like = f"%{q.strip()}%"
        search_cols = [c for c in [
            "asset_tag", "serial_number", "hostname", "ip_address", "mac_address",
            "model", "location", "building", "room", "department",
            "system_owner", "system_owner_name", "instrument_name",
            "instrument_code", "instrument_asset_tag", "onsite_person", "notes",
        ] if c in existing_cols]
        conds.append("(" + " OR ".join(f"{c} LIKE %s" for c in search_cols) + ")")
        params.extend([like] * len(search_cols))
    for col, val in (
        ("is_gmp", is_gmp),
        ("is_vendor_pc", is_vendor_pc),
        ("has_usb_permission", has_usb_permission),
        ("sccm_status", sccm_status),
    ):
        if val.strip() and col in existing_cols:
            conds.append(f"{col}=%s")
            params.append(val.strip())
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    total_row = query_one(f"SELECT COUNT(*) AS cnt FROM gmp_assets {where}", tuple(params) if params else None)
    total = int((total_row or {}).get("cnt") or 0)
    offset = (page - 1) * page_size
    rows = query_all(
        f"SELECT * FROM gmp_assets {where} ORDER BY id DESC LIMIT %s OFFSET %s",
        tuple(params + [page_size, offset]),
    )
    for r in rows:
        _attach_custom_fields(r)
    _attach_asset_anchors(rows)
    return {"total": total, "page": page, "page_size": page_size, "items": rows}


@router.post("/api/gmp")
def create_gmp(body: GmpAssetBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    _require_gmp_enabled()
    data = body.model_dump()
    tag = (data.get("asset_tag") or "").strip()
    if not tag:
        raise HTTPException(status_code=400, detail="计算机资产号不能为空")
    if query_one("SELECT id FROM gmp_assets WHERE asset_tag=%s", (tag,)):
        raise HTTPException(status_code=400, detail=f"计算机资产号 {tag} 已存在")
    cf_json = json.dumps(body.custom_fields or {}, ensure_ascii=False)
    active_cols = [f for f in WRITABLE_FIELDS if f in set(existing_columns("gmp_assets"))]
    cols = ", ".join(active_cols)
    placeholders = ", ".join(["%s"] * len(active_cols))
    vals = [str(data.get(f) or "").strip() for f in active_cols] + [cf_json, user["username"], user["username"]]
    gid = execute(
        f"INSERT INTO gmp_assets ({cols}, custom_fields_json, updated_by, last_modified_by, last_modified_at) VALUES ({placeholders}, %s, %s, %s, NOW())",
        tuple(vals),
    )
    write_log(gid, tag, "GMP新增", user["username"], data.get("system_owner_name", ""), after_obj=data, scope="gmp")
    row = _attach_custom_fields(query_one("SELECT * FROM gmp_assets WHERE id=%s", (gid,)))
    if row:
        _attach_asset_anchors([row])
    return row


@router.put("/api/gmp/{gmp_id}")
def update_gmp(gmp_id: int, body: GmpAssetBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    _require_gmp_enabled()
    old = _attach_custom_fields(query_one("SELECT * FROM gmp_assets WHERE id=%s", (gmp_id,)))
    if not old:
        raise HTTPException(status_code=404, detail="GMP 记录不存在")
    data = body.model_dump()
    tag = (data.get("asset_tag") or "").strip()
    if not tag:
        raise HTTPException(status_code=400, detail="计算机资产号不能为空")
    dup = query_one("SELECT id FROM gmp_assets WHERE asset_tag=%s AND id<>%s", (tag, gmp_id))
    if dup:
        raise HTTPException(status_code=400, detail=f"计算机资产号 {tag} 已被其他记录使用")
    cf_json = json.dumps(body.custom_fields or {}, ensure_ascii=False)
    active_cols = [f for f in WRITABLE_FIELDS if f in set(existing_columns("gmp_assets"))]
    set_clause = ", ".join(f"`{f}`=%s" for f in active_cols)
    vals = [str(data.get(f) or "").strip() for f in active_cols] + [cf_json, user["username"], user["username"], gmp_id]
    execute(
        f"UPDATE gmp_assets SET {set_clause}, custom_fields_json=%s, updated_by=%s, last_modified_by=%s, last_modified_at=NOW() WHERE id=%s",
        tuple(vals),
    )
    changes = compute_diff(old, data, _merged_labels("gmp"))
    write_log(gmp_id, tag, "GMP编辑", user["username"], data.get("system_owner_name", ""), before_obj=old, after_obj=data, scope="gmp", changes=changes)
    row = _attach_custom_fields(query_one("SELECT * FROM gmp_assets WHERE id=%s", (gmp_id,)))
    if row:
        _attach_asset_anchors([row])
    return row


@router.delete("/api/gmp/{gmp_id}")
def delete_gmp(gmp_id: int, user: Dict[str, Any] = Depends(require_roles("admin"))):
    _require_gmp_enabled()
    old = _attach_custom_fields(query_one("SELECT * FROM gmp_assets WHERE id=%s", (gmp_id,)))
    if not old:
        raise HTTPException(status_code=404, detail="GMP 记录不存在")
    execute("DELETE FROM gmp_assets WHERE id=%s", (gmp_id,))
    write_log(gmp_id, old["asset_tag"], "GMP删除", user["username"], old.get("system_owner_name", ""), before_obj=old, scope="gmp")
    return {"ok": True}


@router.post("/api/gmp/batch-delete")
def batch_delete_gmp(body: BatchDeleteBody, user: Dict[str, Any] = Depends(require_roles("admin"))):
    _require_gmp_enabled()
    deleted = 0
    for gmp_id in body.ids:
        old = _attach_custom_fields(query_one("SELECT * FROM gmp_assets WHERE id=%s", (gmp_id,)))
        if not old:
            continue
        execute("DELETE FROM gmp_assets WHERE id=%s", (gmp_id,))
        write_log(gmp_id, old["asset_tag"], "GMP删除", user["username"], old.get("system_owner_name", ""), before_obj=old, scope="gmp", note="批量勾选删除")
        deleted += 1
    return {"ok": True, "deleted": deleted}


@router.get("/api/gmp/import/template")
def download_gmp_template(_: Dict[str, Any] = Depends(get_current_user)):
    _require_gmp_enabled()
    data = generate_gmp_template()
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=local-it-gmp-template.xlsx"},
    )


MAX_IMPORT_BYTES = 10 * 1024 * 1024


@router.post("/api/gmp/import")
def upload_gmp_import(file: UploadFile = File(...), user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    _require_gmp_enabled()
    content = file.file.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=400, detail="导入文件不能超过 10 MB")
    try:
        return import_gmp_file(file.filename or "gmp.xlsx", content, user["username"])
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/gmp/export")
def api_export_gmp(_: Dict[str, Any] = Depends(get_current_user)):
    _require_gmp_enabled()
    try:
        return export_gmp_excel()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
