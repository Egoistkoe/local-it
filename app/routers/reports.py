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

@router.get("/api/import/template")
def download_template(_: Dict[str, Any] = Depends(get_current_user)):
    data = generate_import_template()
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=local-it-import-template.xlsx"},
    )


MAX_IMPORT_BYTES = 10 * 1024 * 1024


@router.post("/api/import/assets")
def upload_import(file: UploadFile = File(...), user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    content = file.file.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=400, detail="导入文件不能超过 10 MB")
    try:
        return import_assets_file(file.filename or "upload.xlsx", content, user["username"])
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/reports/export")
def export_report(body: ReportBody, _: Dict[str, Any] = Depends(get_current_user)):
    try:
        res = generate_report(body.report_type, body.year, body.month)
        res["url"] = f"/api/reports/download/{res['filename']}"
        return res
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/api/reports/history")
def list_report_history(_: Dict[str, Any] = Depends(get_current_user)):
    from datetime import datetime
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    files = []
    for p in REPORTS_DIR.glob("*.xlsx"):
        try:
            st = p.stat()
            files.append({
                "filename": p.name,
                "size_kb": round(st.st_size / 1024, 1),
                "created_at": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                "url": f"/api/reports/download/{p.name}",
            })
        except Exception:
            continue
    files.sort(key=lambda x: x["created_at"], reverse=True)
    return files[:50]


@router.get("/api/reports/download/{filename}")
def download_report(filename: str, _: Dict[str, Any] = Depends(get_current_user)):
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="非法文件名")
    fp = (REPORTS_DIR / filename).resolve()
    if not str(fp).startswith(str(REPORTS_DIR.resolve())) or not fp.exists():
        raise HTTPException(status_code=404, detail="文件不存在")
    return FileResponse(fp, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", filename=filename)
