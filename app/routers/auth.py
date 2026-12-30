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

def _client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return (request.client.host if request.client else "unknown") or "unknown"


@router.post("/api/auth/login")
def login(body: LoginBody, request: Request, response: Response):
    uname = body.username.strip()
    ip = _client_ip(request)
    locked_secs = login_limiter.check_locked(ip, uname)
    if locked_secs:
        mins = max(1, (locked_secs + 59) // 60)
        raise HTTPException(status_code=429, detail=f"登录失败次数过多，为防止账号锁定，请 {mins} 分钟后再试")

    row = query_one("SELECT * FROM admin_users WHERE username=%s", (uname,))
    if row and not int(row.get("is_active", 1)):
        raise HTTPException(status_code=403, detail="该账号已被禁用，请联系管理员")
    if row and row.get("password_hash") != "!LDAP!" and verify_password(body.password, row["password_hash"]):
        login_limiter.record_success(ip, uname)
        token = create_session_token(row)
        response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax", max_age=SESSION_TTL)
        return {"user": {"id": row["id"], "username": row["username"], "display_name": row["display_name"], "role": row["role"]}}

    # Try AD / LDAP fallback when enabled
    ldap_cfg = load_ldap_config()
    if ldap_cfg.get("enabled"):
        try:
            ad_user = authenticate_ldap(ldap_cfg, uname, body.password)
        except Exception as exc:
            login_limiter.record_failure(ip, uname)
            raise HTTPException(status_code=401, detail=f"域控连接失败：{exc}")
        if ad_user:
            short_u = ad_user["username"]
            op_group_dn = (ldap_cfg.get("operator_group_dn") or "").strip()
            in_op_grp = bool(ad_user.get("in_operator_group"))
            row = query_one("SELECT * FROM admin_users WHERE username=%s", (short_u,))
            if not row:
                if op_group_dn:
                    if not in_op_grp:
                        raise HTTPException(status_code=403, detail="域账号验证通过，但你不在指定的 IT 操作员 AD 安全组中，无权访问后台。")
                    target_role = "operator"
                else:
                    def_role = (ldap_cfg.get("default_role") or "none").strip()
                    if def_role not in ROLE_LABELS:
                        raise HTTPException(status_code=403, detail="域账号验证通过，但尚未授权访问后台，请联系管理员在「账号与系统设置 → 账号与权限」中添加此账号。")
                    target_role = def_role
                uid = execute(
                    "INSERT INTO admin_users (username, password_hash, display_name, role) VALUES (%s, %s, %s, %s)",
                    (short_u, "!LDAP!", ad_user.get("display_name") or short_u, target_role),
                )
                row = query_one("SELECT * FROM admin_users WHERE id=%s", (uid,))
            elif op_group_dn and row.get("password_hash") == "!LDAP!" and row.get("role") != "admin" and not in_op_grp:
                execute("UPDATE admin_users SET token_version = token_version + 1 WHERE id=%s", (row["id"],))
                raise HTTPException(status_code=403, detail="你已不在指定的 IT 操作员 AD 安全组中，无法登录后台。")
            if row and not int(row.get("is_active", 1)):
                raise HTTPException(status_code=403, detail="该账号已被禁用，请联系管理员")
            login_limiter.record_success(ip, uname)
            token = create_session_token(row)
            response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax", max_age=SESSION_TTL)
            return {"user": {"id": row["id"], "username": row["username"], "display_name": row["display_name"], "role": row["role"]}}

    locked_now = login_limiter.record_failure(ip, uname)
    if locked_now:
        mins = max(1, (locked_now + 59) // 60)
        raise HTTPException(status_code=429, detail=f"连续登录失败次数过多，已临时锁定 {mins} 分钟")
    raise HTTPException(status_code=401, detail="账号或密码错误")


@router.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@router.get("/api/auth/me")
def me(user: Dict[str, Any] = Depends(get_current_user)):
    return {"user": user}


@router.post("/api/auth/password")
def change_password(body: PasswordBody, response: Response, user: Dict[str, Any] = Depends(get_current_user)):
    if len(body.new_password) < 6:
        raise HTTPException(status_code=400, detail="新密码至少 6 位")
    row = query_one("SELECT * FROM admin_users WHERE id=%s", (user["uid"],))
    if not row or not verify_password(body.old_password, row["password_hash"]):
        raise HTTPException(status_code=400, detail="原密码错误")
    execute(
        "UPDATE admin_users SET password_hash=%s, token_version = token_version + 1 WHERE id=%s",
        (hash_password(body.new_password), user["uid"]),
    )
    refreshed = query_one("SELECT * FROM admin_users WHERE id=%s", (user["uid"],))
    if refreshed:
        response.set_cookie(COOKIE_NAME, create_session_token(refreshed), httponly=True, samesite="lax", max_age=SESSION_TTL)
    return {"ok": True}


@router.get("/api/users")
async def list_admin_users(_: Dict[str, Any] = Depends(require_roles("admin"))):
    return query_all("SELECT id, username, display_name, role, created_at FROM admin_users ORDER BY id ASC")


@router.post("/api/users")
async def create_admin_user(body: AdminUserCreateBody, operator: Dict[str, Any] = Depends(require_roles("admin"))):
    uname = body.username.strip()
    if not uname:
        raise HTTPException(status_code=400, detail="账号名不能为空")
    if len(body.password) < 6:
        raise HTTPException(status_code=400, detail="密码至少 6 位")
    if body.role not in ROLE_LABELS:
        raise HTTPException(status_code=400, detail="无效的角色类型")
    if query_one("SELECT id FROM admin_users WHERE username=%s", (uname,)):
        raise HTTPException(status_code=400, detail=f"账号 {uname} 已存在")
    uid = execute(
        "INSERT INTO admin_users (username, password_hash, display_name, role) VALUES (%s, %s, %s, %s)",
        (uname, hash_password(body.password), body.display_name.strip() or uname, body.role),
    )
    write_log(uid, uname, "新增账号", operator["username"], scope="system", note=f"角色：{ROLE_LABELS[body.role]}")
    return query_one("SELECT id, username, display_name, role, created_at FROM admin_users WHERE id=%s", (uid,))


@router.put("/api/users/{uid}")
def update_admin_user(uid: int, body: AdminUserUpdateBody, operator: Dict[str, Any] = Depends(require_roles("admin"))):
    row = query_one("SELECT * FROM admin_users WHERE id=%s", (uid,))
    if not row:
        raise HTTPException(status_code=404, detail="账号不存在")
    if body.role not in ROLE_LABELS:
        raise HTTPException(status_code=400, detail="无效的角色类型")
    if row["role"] == "admin" and body.role != "admin":
        admin_cnt = int((query_one("SELECT COUNT(*) AS cnt FROM admin_users WHERE role='admin'") or {}).get("cnt") or 0)
        if admin_cnt <= 1:
            raise HTTPException(status_code=400, detail="不能降级最后一个超级管理员账号")
    bump_tv = ", token_version = token_version + 1" if row["role"] != body.role else ""
    execute(f"UPDATE admin_users SET display_name=%s, role=%s{bump_tv} WHERE id=%s", (body.display_name.strip() or row["username"], body.role, uid))
    write_log(uid, row["username"], "修改角色", operator["username"], scope="system", note=f"{ROLE_LABELS.get(row['role'], row['role'])} → {ROLE_LABELS[body.role]}")
    return query_one("SELECT id, username, display_name, role, created_at FROM admin_users WHERE id=%s", (uid,))


@router.post("/api/users/{uid}/password")
def reset_admin_user_password(uid: int, body: AdminResetPwdBody, operator: Dict[str, Any] = Depends(require_roles("admin"))):
    if len(body.new_password) < 6:
        raise HTTPException(status_code=400, detail="新密码至少 6 位")
    row = query_one("SELECT username FROM admin_users WHERE id=%s", (uid,))
    if not row:
        raise HTTPException(status_code=404, detail="账号不存在")
    execute("UPDATE admin_users SET password_hash=%s, token_version = token_version + 1 WHERE id=%s", (hash_password(body.new_password), uid))
    write_log(uid, row["username"], "重置密码", operator["username"], scope="system", note="管理员重置密码")
    return {"ok": True}


@router.delete("/api/users/{uid}")
async def delete_admin_user(uid: int, operator: Dict[str, Any] = Depends(require_roles("admin"))):
    if uid == operator["uid"]:
        raise HTTPException(status_code=400, detail="不能删除当前正在登录的账号")
    row = query_one("SELECT * FROM admin_users WHERE id=%s", (uid,))
    if not row:
        raise HTTPException(status_code=404, detail="账号不存在")
    if row["role"] == "admin":
        admin_cnt = int((query_one("SELECT COUNT(*) AS cnt FROM admin_users WHERE role='admin'") or {}).get("cnt") or 0)
        if admin_cnt <= 1:
            raise HTTPException(status_code=400, detail="不能删除最后一个超级管理员账号")
    execute("DELETE FROM admin_users WHERE id=%s", (uid,))
    write_log(uid, row["username"], "删除账号", operator["username"], scope="system", note=f"原角色：{ROLE_LABELS.get(row['role'], row['role'])}")
    return {"ok": True}
