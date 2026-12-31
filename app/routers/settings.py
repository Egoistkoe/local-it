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

@router.get("/api/brand")
def api_get_brand():
    return _brand_response(load_brand_config())


@router.post("/api/brand")
def api_save_brand(body: BrandConfigBody, _: Dict[str, Any] = Depends(require_roles("admin"))):
    cfg = load_brand_config()
    if body.site_name is not None:
        cfg["site_name"] = body.site_name.strip() or "local-it"
    if body.site_subtitle is not None:
        cfg["site_subtitle"] = body.site_subtitle.strip()
    if body.brand_color is not None and re.match(r"^#[0-9a-fA-F]{6}$", body.brand_color.strip()):
        cfg["brand_color"] = body.brand_color.strip()
    if body.footer_text is not None:
        cfg["footer_text"] = body.footer_text.strip()
    return _brand_response(save_brand_config(cfg))


@router.post("/api/brand/logo")
def api_upload_brand_logo(file: UploadFile = File(...), _: Dict[str, Any] = Depends(require_roles("admin"))):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        raise HTTPException(status_code=400, detail="仅支持上传 PNG / JPG / WEBP 格式的 Logo（出于安全考虑禁止 SVG）")
    content = file.file.read(2 * 1024 * 1024 + 1)
    if len(content) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Logo 文件不能超过 2 MB")
    BRAND_DIR.mkdir(parents=True, exist_ok=True)
    for old in BRAND_DIR.glob("logo.*"):
        try:
            old.unlink()
        except Exception:
            pass
    fname = f"logo{ext}"
    (BRAND_DIR / fname).write_bytes(content)
    cfg = load_brand_config()
    cfg["logo_filename"] = fname
    return _brand_response(save_brand_config(cfg))


@router.get("/api/brand/logo")
def api_serve_brand_logo():
    cfg = load_brand_config()
    fname = cfg.get("logo_filename") or ""
    if not fname or "/" in fname or "\\" in fname or ".." in fname:
        raise HTTPException(status_code=404, detail="未上传 Logo")
    fp = BRAND_DIR / fname
    if not fp.exists():
        raise HTTPException(status_code=404, detail="Logo 不存在")
    suffix = fp.suffix.lower()
    media = {
        ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".webp": "image/webp", ".svg": "image/svg+xml",
    }.get(suffix, "application/octet-stream")
    headers = {"X-Content-Type-Options": "nosniff"}
    if suffix == ".svg":
        headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return FileResponse(fp, media_type=media, headers=headers)


@router.delete("/api/brand/logo")
def api_delete_brand_logo(_: Dict[str, Any] = Depends(require_roles("admin"))):
    cfg = load_brand_config()
    fname = cfg.get("logo_filename") or ""
    if fname and (BRAND_DIR / fname).exists():
        try:
            (BRAND_DIR / fname).unlink()
        except Exception:
            pass
    cfg["logo_filename"] = ""
    return _brand_response(save_brand_config(cfg))


@router.get("/api/ldap/config")
def get_ldap_cfg(_: Dict[str, Any] = Depends(require_roles("admin"))):
    return mask_ldap_config(load_ldap_config())


@router.post("/api/ldap/config")
def save_ldap_cfg(body: LdapConfigBody, _: Dict[str, Any] = Depends(require_roles("admin"))):
    cfg = load_ldap_config()
    if body.enabled is not None:
        cfg["enabled"] = bool(body.enabled)
    if body.server_url is not None:
        cfg["server_url"] = body.server_url.strip()
    if body.domain is not None:
        cfg["domain"] = body.domain.strip()
    if body.base_dn is not None:
        cfg["base_dn"] = body.base_dn.strip()
    if body.bind_dn is not None:
        cfg["bind_dn"] = body.bind_dn.strip()
    if body.bind_password is not None and body.bind_password.strip() and body.bind_password != "******":
        cfg["bind_password"] = body.bind_password
    if body.user_filter is not None and body.user_filter.strip():
        cfg["user_filter"] = body.user_filter.strip()
    if body.operator_group_dn is not None:
        cfg["operator_group_dn"] = body.operator_group_dn.strip()
    if body.default_role is not None:
        dr = body.default_role.strip() or "none"
        if dr not in ("none", "auditor", "operator"):
            raise HTTPException(status_code=400, detail="非组内默认角色仅支持 none（拒绝访问）、auditor 或 operator")
        cfg["default_role"] = dr
    if body.verify_cert is not None:
        cfg["verify_cert"] = bool(body.verify_cert)
    return mask_ldap_config(save_ldap_config(cfg))


@router.post("/api/ldap/test")
def api_test_ldap(_: Dict[str, Any] = Depends(require_roles("admin"))):
    try:
        return test_ldap_connection(load_ldap_config())
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/ldap/sync-employees")
def api_sync_ldap_employees(user: Dict[str, Any] = Depends(require_roles("admin"))):
    try:
        res = sync_ldap_employees(load_ldap_config())
        write_log(None, "AD同步", "员工同步", user["username"], scope="system", note=f"从 AD 同步员工：新增 {res['created']} 人，更新 {res['updated']} 人")
        return res
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/ai/config")
def get_ai_cfg(_: Dict[str, Any] = Depends(require_roles("admin"))):
    return mask_ai_config(load_ai_config())


@router.post("/api/ai/config")
def save_ai_cfg(body: AiConfigBody, _: Dict[str, Any] = Depends(require_roles("admin"))):
    cfg = load_ai_config()
    if body.llm_base_url is not None:
        cfg["llm_base_url"] = body.llm_base_url.strip()
    if body.llm_api_key is not None and body.llm_api_key.strip() and "..." not in body.llm_api_key and body.llm_api_key != "******":
        cfg["llm_api_key"] = body.llm_api_key.strip()
    if body.llm_model is not None:
        cfg["llm_model"] = body.llm_model.strip()
    if body.system_prompt is not None:
        cfg["system_prompt"] = body.system_prompt.strip()
    if body.require_confirm_for_writes is not None:
        cfg["require_confirm_for_writes"] = bool(body.require_confirm_for_writes)
    return mask_ai_config(save_ai_config(cfg))


@router.post("/api/ai/test")
async def test_ai_cfg(_: Dict[str, Any] = Depends(require_roles("admin"))):
    try:
        return await test_llm(load_ai_config())
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/ai/chat")
async def ai_chat(body: ChatBody, user: Dict[str, Any] = Depends(get_current_user)):
    if not body.message.strip():
        raise HTTPException(status_code=400, detail="消息不能为空")
    try:
        return await run_chat(load_ai_config(), body.history, body.message.strip(), user["username"], user_role=user.get("role", "auditor"))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/ai/confirm")
def ai_confirm(body: ConfirmBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    ok, tool_name, result = execute_pending_action(
        body.action_id,
        body.approve,
        approver=user["username"],
        approver_role=user.get("role", "auditor"),
    )
    return {"ok": ok, "tool_name": tool_name, "result": result}
