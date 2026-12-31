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
    ASSET_ANCHOR_KEYS, ASSET_CORE_LOCKED_KEYS, ASSET_ENGINE_KEYS, ASSET_LABELS, EXCLUDED_AUDIT_KEYS, GMP_LABELS,
    _attach_asset_anchors, _attach_custom_fields, _brand_response, _count_field_usage,
    _default_layout_items, _get_cf_defs, _get_module, _merged_labels, _module_table, _require_module,
    resolve_master_asset, resolve_ref_value,
)

router = APIRouter()

@router.get("/api/custom-fields")
def api_list_custom_fields(scope: str = Query(default=""), _: Dict[str, Any] = Depends(get_current_user)):
    if scope.strip():
        return _get_cf_defs(scope.strip())
    return query_all("SELECT * FROM custom_field_defs ORDER BY scope ASC, sort_order ASC, id ASC")


@router.post("/api/custom-fields")
def api_create_custom_field(body: CustomFieldBody, _: Dict[str, Any] = Depends(require_roles("admin"))):
    scope = body.scope.strip()
    _require_module(scope)
    label = body.label.strip()
    if not label:
        raise HTTPException(status_code=400, detail="字段显示名称不能为空")
    raw_key = body.field_key.strip().lower()
    if not raw_key:
        raw_key = re.sub(r"[^a-z0-9_]", "_", label.lower()).strip("_")
    if not raw_key or not re.match(r"^[a-z0-9_]+$", raw_key):
        raw_key = f"cf_{abs(hash(label)) % 1000000}"
    if query_one("SELECT id FROM custom_field_defs WHERE scope=%s AND field_key=%s", (scope, raw_key)):
        raise HTTPException(status_code=400, detail=f"字段标识 {raw_key} 已存在")
    opts_json = json.dumps([o.strip() for o in body.options if o.strip()], ensure_ascii=False)
    cats_list = [c.strip() for c in (body.categories or []) if c.strip()]
    cats_json = json.dumps(cats_list, ensure_ascii=False)
    cid = execute(
        "INSERT INTO custom_field_defs (scope, field_key, label, field_type, options_json, categories_json) VALUES (%s, %s, %s, %s, %s, %s)",
        (scope, raw_key, label, body.field_type.strip() or "text", opts_json, cats_json),
    )
    return {
        "id": cid, "scope": scope, "field_key": raw_key, "label": label,
        "field_type": body.field_type, "options": json.loads(opts_json), "categories": cats_list,
    }


@router.get("/api/fields/check-usage")
def api_check_field_usage(
    scope: str = Query(...),
    key: str = Query(...),
    _: Dict[str, Any] = Depends(get_current_user),
):
    _require_module(scope.strip())
    return _count_field_usage(scope.strip(), key.strip())


@router.delete("/api/custom-fields/{cf_id}")
def api_delete_custom_field(cf_id: int, _: Dict[str, Any] = Depends(require_roles("admin"))):
    row = query_one("SELECT scope, field_key, label FROM custom_field_defs WHERE id=%s", (cf_id,))
    if not row:
        raise HTTPException(status_code=404, detail="字段不存在")
    usage = _count_field_usage(row["scope"], f"cf:{row['field_key']}")
    if usage["count"] > 0:
        sample = "、".join(usage["sample_tags"])
        raise HTTPException(
            status_code=400,
            detail=f"字段「{row['label']}」在台账中仍有 {usage['count']} 条记录包含数据（如：{sample}），请先到台账中清空或删除对应数据后再删除此字段！",
        )
    execute("DELETE FROM custom_field_defs WHERE id=%s", (cf_id,))
    layouts = load_layouts()
    cf_layout_key = f"cf:{row['field_key']}"
    if row["scope"] in layouts:
        layouts[row["scope"]] = [x for x in layouts[row["scope"]] if x.get("key") != cf_layout_key]
        save_layouts(layouts)
    return {"ok": True}


@router.post("/api/fields/drop")
def api_drop_default_field(body: DropFieldBody, user: Dict[str, Any] = Depends(require_roles("admin"))):
    scope = body.scope.strip()
    key = body.key.strip()
    _require_module(scope)
    if key in ("id", "asset_tag", "created_at", "updated_at", "updated_by", "last_modified_at", "last_modified_by", "custom_fields_json"):
        raise HTTPException(status_code=400, detail=f"系统核心字段「{key}」不允许物理删除")
    if scope == "asset" and key in ASSET_CORE_LOCKED_KEYS:
        lbl = ASSET_LABELS.get(key, key)
        role_desc = "跨表锚定核心键（固资号 / SN）" if key in ASSET_ANCHOR_KEYS else "流转引擎核心键（状态 / 领用人）"
        raise HTTPException(status_code=400, detail=f"「{lbl}」属于{role_desc}，禁止删除；其余描述字段均可自由增删")
    table = _module_table(scope)
    if scope not in ("asset", "gmp"):
        raise HTTPException(status_code=400, detail="自定义台账请直接删除对应自定义字段")
    allowed = set(WRITABLE_FIELDS) if scope == "gmp" else set(ASSET_LABELS.keys())
    if key not in allowed:
        raise HTTPException(status_code=400, detail=f"不支持删除字段：{key}")

    usage = _count_field_usage(scope, key)
    if usage["count"] > 0:
        sample = "、".join(usage["sample_tags"])
        raise HTTPException(
            status_code=400,
            detail=f"字段「{key}」在台账中仍有 {usage['count']} 条记录包含数据（如：{sample}），请先到台账中清空或删除对应数据后再删除此字段！",
        )

    existing = set(existing_columns(table))
    if key in existing:
        execute(f"ALTER TABLE {quote_ident(table)} DROP COLUMN {quote_ident(key)}")

    layouts = load_layouts()
    if scope in layouts:
        layouts[scope] = [x for x in layouts[scope] if x.get("key") != key]
        save_layouts(layouts)

    write_log(None, key, "删除字段", user["username"], scope=scope, note=f"已从数据库表 {table} 物理删除字段 `{key}`")
    return {"ok": True, "dropped": key}


@router.post("/api/custom-fields/reorder")
def api_reorder_custom_fields(body: CustomFieldReorderBody, _: Dict[str, Any] = Depends(require_roles("admin"))):
    _require_module(body.scope.strip())
    for idx, cf_id in enumerate(body.ordered_ids):
        execute("UPDATE custom_field_defs SET sort_order=%s WHERE id=%s AND scope=%s", (idx, cf_id, body.scope.strip()))
    return {"ok": True}


@router.get("/api/layouts/{scope}")
def api_get_layout(scope: str, _: Dict[str, Any] = Depends(get_current_user)):
    scope_clean = scope.strip()
    _require_module(scope_clean)
    defaults = _default_layout_items(scope_clean)
    default_map = {item["key"]: item for item in defaults}
    saved = load_layouts().get(scope_clean) or []
    result: List[Dict[str, Any]] = []
    seen = set()
    deleted_keys = set()
    for s in saved:
        k = str(s.get("key") or "").strip()
        if not k or k in EXCLUDED_AUDIT_KEYS:
            continue
        if s.get("deleted"):
            is_locked_anchor = (scope_clean == "asset" and k in ASSET_CORE_LOCKED_KEYS) or (
                scope_clean not in ("asset", "gmp") and k in ASSET_ANCHOR_KEYS
            )
            if not is_locked_anchor:
                deleted_keys.add(k)
                continue
        # Live VLOOKUP reference columns to master asset table (for non-asset sub-ledgers)
        if k.startswith("ref:") and scope_clean != "asset":
            if k in seen:
                continue
            ref_key = str(s.get("ref_key") or k[4:]).strip()
            if not ref_key:
                continue
            result.append({
                "key": k,
                "ref_key": ref_key,
                "label": str(s.get("label") or ref_key).strip(),
                "group": str(s.get("group") or "主资产实时引用").strip(),
                "is_custom": False,
                "is_ref": True,
                "visible": bool(s.get("visible", True)),
                "locked": False,
                "lock_role": "",
                "field_type": "ref",
                "options": [],
                "categories": [],
            })
            seen.add(k)
            continue
        if k in default_map and k not in seen:
            item = dict(default_map[k])
            if scope_clean == "asset":
                item["locked"] = k in ASSET_CORE_LOCKED_KEYS
                item["lock_role"] = "anchor" if k in ASSET_ANCHOR_KEYS else ("engine" if k in ASSET_ENGINE_KEYS else "")
            elif scope_clean not in ("asset", "gmp"):
                item["locked"] = k in ASSET_ANCHOR_KEYS
                item["lock_role"] = "anchor" if k in ASSET_ANCHOR_KEYS else ""
            item["visible"] = bool(s.get("visible", True))
            if s.get("label"):
                item["label"] = str(s["label"]).strip()
            if s.get("group"):
                item["group"] = str(s["group"]).strip()
            if s.get("field_type"):
                item["field_type"] = str(s["field_type"]).strip()
            if isinstance(s.get("options"), list):
                item["options"] = [str(o).strip() for o in s["options"] if str(o).strip()]
            if isinstance(s.get("categories"), list):
                item["categories"] = [str(c).strip() for c in s["categories"] if str(c).strip()]
            if "kpi_pin" in s:
                item["kpi_pin"] = bool(s.get("kpi_pin"))
            if "kpi_match" in s:
                item["kpi_match"] = str(s.get("kpi_match") or "").strip()
            if s.get("kpi_color"):
                item["kpi_color"] = str(s["kpi_color"]).strip()
            if "kpi_label" in s:
                item["kpi_label"] = str(s.get("kpi_label") or "").strip()
            result.append(item)
            seen.add(k)
    for item in defaults:
        if item["key"] not in seen and item["key"] not in deleted_keys and item["key"] not in EXCLUDED_AUDIT_KEYS:
            result.append(item)
    return result


@router.post("/api/layouts/{scope}")
def api_save_layout(scope: str, body: LayoutSaveBody, _: Dict[str, Any] = Depends(require_roles("admin"))):
    scope = scope.strip()
    _require_module(scope)
    cleaned = []
    for it in body.items:
        k = str(it.get("key") or "").strip()
        if not k or k in EXCLUDED_AUDIT_KEYS:
            continue
        if k.startswith("ref:") and scope != "asset":
            ref_key = str(it.get("ref_key") or k[4:]).strip()
            if not ref_key or it.get("deleted"):
                continue
            cleaned.append({
                "key": k,
                "ref_key": ref_key,
                "is_ref": True,
                "label": str(it.get("label") or ref_key).strip(),
                "group": str(it.get("group") or "主资产实时引用").strip(),
                "visible": bool(it.get("visible", True)),
                "field_type": "ref",
            })
            continue
        entry: Dict[str, Any] = {
            "key": k,
            "visible": bool(it.get("visible", True)),
        }
        if it.get("deleted"):
            if scope == "asset" and k in ASSET_CORE_LOCKED_KEYS:
                lbl = ASSET_LABELS.get(k, k)
                raise HTTPException(status_code=400, detail=f"资产核心骨架字段「{lbl}」不允许删除，请改用「隐藏」")
            if scope not in ("asset", "gmp") and k in ASSET_ANCHOR_KEYS:
                lbl = it.get("label") or k
                raise HTTPException(status_code=400, detail=f"业务台账核心锚点字段「{lbl}」不允许删除，请改用「隐藏」")
            usage = _count_field_usage(scope, k)
            if usage["count"] > 0:
                sample = "、".join(usage["sample_tags"])
                lbl = it.get("label") or k
                raise HTTPException(
                    status_code=400,
                    detail=f"字段「{lbl}」在台账中仍有 {usage['count']} 条记录包含数据（如：{sample}），请先到台账中清空或删除对应数据后再删除此字段！",
                )
            entry["deleted"] = True
        if it.get("label"):
            entry["label"] = str(it["label"]).strip()
        if it.get("group"):
            entry["group"] = str(it["group"]).strip()
        if it.get("field_type"):
            entry["field_type"] = str(it["field_type"]).strip()
        if isinstance(it.get("options"), list):
            entry["options"] = [str(o).strip() for o in it["options"] if str(o).strip()]
        if isinstance(it.get("categories"), list):
            cats = [str(c).strip() for c in it["categories"] if str(c).strip()]
            entry["categories"] = cats
            if k.startswith("cf:"):
                try:
                    execute(
                        "UPDATE custom_field_defs SET categories_json=%s WHERE scope=%s AND field_key=%s",
                        (json.dumps(cats, ensure_ascii=False), scope, k[3:]),
                    )
                except Exception:
                    pass
        if "kpi_pin" in it:
            entry["kpi_pin"] = bool(it.get("kpi_pin"))
        if "kpi_match" in it:
            entry["kpi_match"] = str(it.get("kpi_match") or "").strip()
        if it.get("kpi_color"):
            entry["kpi_color"] = str(it["kpi_color"]).strip()
        if "kpi_label" in it:
            entry["kpi_label"] = str(it.get("kpi_label") or "").strip()
        cleaned.append(entry)
    layouts = load_layouts()
    layouts[scope] = cleaned
    save_layouts(layouts)
    return {"ok": True}


@router.delete("/api/layouts/{scope}")
def api_reset_layout(scope: str, _: Dict[str, Any] = Depends(require_roles("admin"))):
    scope = scope.strip()
    _require_module(scope)
    layouts = load_layouts()
    layouts.pop(scope, None)
    save_layouts(layouts)
    return {"ok": True}


class FieldOptionsBody(BaseModel):
    key: str
    options: Optional[List[str]] = None
    add_option: str = ""
    enable_select: bool = True


@router.post("/api/layouts/{scope}/options")
def api_update_field_options(
    scope: str,
    body: FieldOptionsBody,
    user: Dict[str, Any] = Depends(require_roles("admin", "operator")),
):
    scope = scope.strip()
    key = body.key.strip()
    _require_module(scope)
    if not key:
        raise HTTPException(status_code=400, detail="字段 key 不能为空")

    current = api_get_layout(scope, user)
    target = next((x for x in current if x.get("key") == key), None)
    if not target:
        raise HTTPException(status_code=404, detail=f"未找到字段：{key}")

    if body.options is not None:
        raw_opts = body.options
    else:
        raw_opts = list(target.get("options") or [])
        if body.add_option.strip():
            raw_opts.append(body.add_option.strip())

    seen = set()
    deduped: List[str] = []
    for o in raw_opts:
        s = str(o or "").strip()
        if s and s not in seen:
            seen.add(s)
            deduped.append(s)

    next_type = "select" if body.enable_select else "text"
    next_opts = deduped if body.enable_select else []

    # Preserve original saved layout entries (including deleted: true markers)
    layouts = load_layouts()
    raw_saved = [dict(x) for x in (layouts.get(scope) or []) if isinstance(x, dict)]
    updated_existing = False
    for entry in raw_saved:
        if str(entry.get("key") or "").strip() == key and not entry.get("deleted"):
            entry["field_type"] = next_type
            entry["options"] = next_opts
            updated_existing = True
            break
    if not updated_existing:
        raw_saved.append({
            "key": key,
            "visible": bool(target.get("visible", True)),
            "label": target.get("label") or key,
            "group": target.get("group") or "基础信息",
            "field_type": next_type,
            "options": next_opts,
        })

    layouts[scope] = raw_saved
    save_layouts(layouts)

    if key.startswith("cf:"):
        try:
            execute(
                "UPDATE custom_field_defs SET field_type=%s, options_json=%s WHERE scope=%s AND field_key=%s",
                (next_type, json.dumps(next_opts, ensure_ascii=False), scope, key[3:]),
            )
        except Exception:
            pass

    return {"ok": True, "key": key, "field_type": next_type, "options": next_opts}


@router.get("/api/modules")
def api_list_modules(_: Dict[str, Any] = Depends(get_current_user)):
    rows = query_all("SELECT * FROM ledger_modules ORDER BY sort_order ASC, id ASC")
    out = []
    for r in rows:
        cnt = 0
        try:
            c_row = query_one(f"SELECT COUNT(*) AS cnt FROM `{r['table_name']}`")
            cnt = int((c_row or {}).get("cnt") or 0)
        except Exception:
            cnt = 0
        out.append({
            "id": r["id"],
            "module_key": r["module_key"],
            "name": r["name"],
            "description": r.get("description") or "",
            "color": r.get("color") or "#2563eb",
            "table_name": r["table_name"],
            "is_builtin": bool(r.get("is_builtin")),
            "visible": bool(r.get("visible", 1)),
            "sort_order": int(r.get("sort_order") or 0),
            "record_count": cnt,
        })
    return out


@router.post("/api/modules")
def api_create_module(body: ModuleCreateBody, user: Dict[str, Any] = Depends(require_roles("admin"))):
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="台账名称不能为空")
    reserved_keys = ("asset", "gmp", "dashboard", "employees", "logs", "cfields", "reports", "settings", "system")
    explicit_key = body.module_key.strip().lower()
    raw_key = explicit_key
    if not raw_key:
        raw_key = re.sub(r"[^a-z0-9_]", "_", name.lower()).strip("_")
    if not raw_key or not re.match(r"^[a-z][a-z0-9_]{1,40}$", raw_key):
        raw_key = f"mod_{abs(hash(name)) % 1000000}"
    if raw_key in reserved_keys:
        if explicit_key:
            raise HTTPException(status_code=400, detail=f"模块标识「{raw_key}」为系统保留字，请更换")
        raw_key = f"mod_{raw_key}"
    if query_one("SELECT id FROM ledger_modules WHERE module_key=%s", (raw_key,)):
        if explicit_key:
            raise HTTPException(status_code=400, detail=f"模块标识「{raw_key}」已存在")
        raw_key = f"{raw_key}_{abs(hash(f'{name}_{raw_key}')) % 10000}"

    table_name = f"dyn_ledger_{raw_key}"
    q_table = quote_ident(table_name)
    execute(
        f"""
        CREATE TABLE IF NOT EXISTS {q_table} (
            id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
            asset_tag VARCHAR(128) NOT NULL UNIQUE,
            serial_number VARCHAR(128) NOT NULL DEFAULT '',
            custom_fields_json LONGTEXT NULL,
            created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            updated_by VARCHAR(100) NOT NULL DEFAULT '',
            INDEX idx_dyn_sn (serial_number)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    max_row = query_one("SELECT COALESCE(MAX(sort_order), 0) AS m FROM ledger_modules")
    next_order = int((max_row or {}).get("m") or 0) + 1
    mid = execute(
        "INSERT INTO ledger_modules (module_key, name, description, color, table_name, is_builtin, visible, sort_order) VALUES (%s, %s, %s, %s, %s, 0, 1, %s)",
        (raw_key, name, body.description.strip(), body.color.strip() or "#2563eb", table_name, next_order),
    )
    write_log(mid, name, "新增台账模块", user["username"], scope="system", note=f"创建模块化台账 {name} ({raw_key})，数据表 {table_name}（默认绑定固资号+SN双锚点）")
    return query_one("SELECT * FROM ledger_modules WHERE id=%s", (mid,))


@router.put("/api/modules/{module_key}")
def api_update_module(module_key: str, body: ModuleUpdateBody, user: Dict[str, Any] = Depends(require_roles("admin"))):
    mod = _require_module(module_key)
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="台账名称不能为空")
    execute(
        "UPDATE ledger_modules SET name=%s, description=%s, color=%s, visible=%s WHERE module_key=%s",
        (name, body.description.strip(), body.color.strip() or "#2563eb", 1 if body.visible else 0, module_key),
    )
    write_log(mod["id"], name, "修改台账模块", user["username"], scope="system", note=f"更新模块 {module_key} 名称/颜色/显隐")
    return query_one("SELECT * FROM ledger_modules WHERE module_key=%s", (module_key,))


@router.post("/api/modules/reorder")
def api_reorder_modules(body: ModuleReorderBody, _: Dict[str, Any] = Depends(require_roles("admin"))):
    for idx, key in enumerate(body.ordered_keys):
        execute("UPDATE ledger_modules SET sort_order=%s WHERE module_key=%s", (idx, key.strip()))
    return {"ok": True}


def _reject_builtin_ledger(mod: Dict[str, Any], module_key: str) -> None:
    if (
        bool(mod.get("is_builtin"))
        or module_key.strip() in ("asset", "gmp")
        or mod.get("table_name") in ("assets", "gmp_assets")
    ):
        raise HTTPException(status_code=400, detail="专用表台账（资产台账 / GMP 台账）请使用专用接口访问，禁止通过动态台账接口操作")


@router.delete("/api/modules/{module_key}")
def api_delete_module(module_key: str, user: Dict[str, Any] = Depends(require_roles("admin"))):
    mod = _require_module(module_key)
    table_name = mod["table_name"]
    if (
        bool(mod.get("is_builtin"))
        or module_key.strip() == "asset"
        or table_name == "assets"
    ):
        raise HTTPException(status_code=400, detail=f"「{mod['name']}」为系统核心主资产台账，不允许删除")
    q_table = quote_ident(table_name)
    cnt = 0
    try:
        cnt_row = query_one(f"SELECT COUNT(*) AS cnt FROM {q_table}")
        cnt = int((cnt_row or {}).get("cnt") or 0)
    except Exception:
        cnt = 0
    if cnt > 0:
        raise HTTPException(status_code=400, detail=f"台账「{mod['name']}」中仍有 {cnt} 条记录，请先进入该台账清空所有记录后再删除整个台账模块！")

    execute(f"DROP TABLE IF EXISTS {q_table}")
    execute("DELETE FROM custom_field_defs WHERE scope=%s", (module_key,))
    execute("DELETE FROM ledger_modules WHERE module_key=%s", (module_key,))
    layouts = load_layouts()
    if module_key in layouts:
        layouts.pop(module_key, None)
        save_layouts(layouts)
    write_log(mod["id"], mod["name"], "删除台账模块", user["username"], scope="system", note=f"已物理删除台账模块 {mod['name']} ({module_key}) 及数据表 {table_name}")
    return {"ok": True, "deleted": module_key}


@router.get("/api/ledgers/{module_key}/kpi")
def api_ledger_kpi(module_key: str, user: Dict[str, Any] = Depends(get_current_user)):
    mod = _require_module(module_key)
    table = mod["table_name"]
    q_table = quote_ident(table)
    layout = api_get_layout(module_key, user)
    total = 0
    try:
        trow = query_one(f"SELECT COUNT(*) AS cnt FROM {q_table}")
        total = int((trow or {}).get("cnt") or 0)
    except Exception:
        return [{"label": f"{mod['name']}总数", "value": 0, "color": "slate"}]

    cards: List[Dict[str, Any]] = [
        {"label": f"{mod['name']}总数", "value": total, "color": "slate"}
    ]
    pinned = [c for c in layout if c.get("kpi_pin")]
    if not pinned:
        return cards

    existing_cols = set(existing_columns(table))
    cf_rows: Optional[List[Dict[str, Any]]] = None
    for c in pinned:
        key = c["key"]
        match_val = str(c.get("kpi_match") or "").strip()
        lbl = str(c.get("kpi_label") or "").strip() or (f"{c['label']} = {match_val}" if match_val else c["label"])
        color = str(c.get("kpi_color") or "blue").strip()
        cnt = 0
        if key.startswith("cf:"):
            cf_key = key[3:]
            if cf_rows is None:
                cf_rows = query_all(f"SELECT custom_fields_json FROM {q_table} WHERE custom_fields_json IS NOT NULL AND custom_fields_json <> ''")
            for r in cf_rows:
                try:
                    cf = json.loads(r.get("custom_fields_json") or "{}")
                except Exception:
                    cf = {}
                val = str(cf.get(cf_key) or "").strip()
                if (match_val and val == match_val) or (not match_val and val != ""):
                    cnt += 1
        elif key in existing_cols:
            q_key = quote_ident(key)
            if match_val:
                crow = query_one(f"SELECT COUNT(*) AS cnt FROM {q_table} WHERE TRIM(COALESCE({q_key}, ''))=%s", (match_val,))
            else:
                crow = query_one(f"SELECT COUNT(*) AS cnt FROM {q_table} WHERE TRIM(COALESCE({q_key}, '')) <> ''")
            cnt = int((crow or {}).get("cnt") or 0)
        cards.append({"label": lbl, "value": cnt, "color": color, "key": key, "match_val": match_val})
    return cards


@router.get("/api/ledgers/{module_key}/records")
def api_list_dyn_records(
    module_key: str,
    q: str = Query(default=""),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=5, le=200),
    _: Dict[str, Any] = Depends(get_current_user),
):
    mod = _require_module(module_key)
    _reject_builtin_ledger(mod, module_key)
    q_table = quote_ident(mod["table_name"])
    has_sn = "serial_number" in set(existing_columns(mod["table_name"]))
    conds: List[str] = []
    params: List[Any] = []
    if q.strip():
        like = f"%{q.strip()}%"
        if has_sn:
            conds.append("(asset_tag LIKE %s OR serial_number LIKE %s OR custom_fields_json LIKE %s)")
            params.extend([like, like, like])
        else:
            conds.append("(asset_tag LIKE %s OR custom_fields_json LIKE %s)")
            params.extend([like, like])
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    total_row = query_one(f"SELECT COUNT(*) AS cnt FROM {q_table} {where}", tuple(params) if params else None)
    total = int((total_row or {}).get("cnt") or 0)
    offset = (page - 1) * page_size
    rows = query_all(
        f"SELECT * FROM {q_table} {where} ORDER BY id DESC LIMIT %s OFFSET %s",
        tuple(params + [page_size, offset]),
    )
    for r in rows:
        _attach_custom_fields(r)
        r.setdefault("serial_number", "")
    _attach_asset_anchors(rows)
    return {"total": total, "page": page, "page_size": page_size, "items": rows}


def _auto_resolve_dyn_anchors(tag: str, sn: str) -> tuple:
    """Resolve missing asset_tag <-> serial_number pair from master assets table if matched."""
    t = str(tag or "").strip()
    s = str(sn or "").strip()
    if t and not s:
        m = resolve_master_asset(asset_tag=t)
        if m and m.get("serial_number"):
            s = str(m["serial_number"]).strip()
    elif not t and s:
        m = resolve_master_asset(serial_number=s)
        if m and m.get("asset_tag"):
            t = str(m["asset_tag"]).strip()
    return t, s


@router.post("/api/ledgers/{module_key}/records")
def api_create_dyn_record(module_key: str, body: DynRecordBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    mod = _require_module(module_key)
    _reject_builtin_ledger(mod, module_key)
    q_table = quote_ident(mod["table_name"])
    has_sn = "serial_number" in set(existing_columns(mod["table_name"]))
    tag, sn = _auto_resolve_dyn_anchors(body.asset_tag, body.serial_number)
    if not tag:
        raise HTTPException(status_code=400, detail="固资号 / 编号不能为空")
    if query_one(f"SELECT id FROM {q_table} WHERE asset_tag=%s", (tag,)):
        raise HTTPException(status_code=400, detail=f"编号 {tag} 已存在")
    cf_json = json.dumps(body.custom_fields or {}, ensure_ascii=False)
    if has_sn:
        rid = execute(
            f"INSERT INTO {q_table} (asset_tag, serial_number, custom_fields_json, updated_by) VALUES (%s, %s, %s, %s)",
            (tag, sn, cf_json, user["username"]),
        )
    else:
        rid = execute(
            f"INSERT INTO {q_table} (asset_tag, custom_fields_json, updated_by) VALUES (%s, %s, %s)",
            (tag, cf_json, user["username"]),
        )
    write_log(rid, tag, f"{mod['name']}新增", user["username"], after_obj={"asset_tag": tag, "serial_number": sn, "custom_fields": body.custom_fields}, scope=module_key)
    row = _attach_custom_fields(query_one(f"SELECT * FROM {q_table} WHERE id=%s", (rid,)))
    if row:
        row.setdefault("serial_number", sn)
        _attach_asset_anchors([row])
    return row


@router.put("/api/ledgers/{module_key}/records/{rid}")
def api_update_dyn_record(module_key: str, rid: int, body: DynRecordBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    mod = _require_module(module_key)
    _reject_builtin_ledger(mod, module_key)
    q_table = quote_ident(mod["table_name"])
    has_sn = "serial_number" in set(existing_columns(mod["table_name"]))
    old = _attach_custom_fields(query_one(f"SELECT * FROM {q_table} WHERE id=%s", (rid,)))
    if not old:
        raise HTTPException(status_code=404, detail="记录不存在")
    tag = body.asset_tag.strip()
    sn = body.serial_number.strip()
    if not tag:
        raise HTTPException(status_code=400, detail="固资号 / 编号不能为空")
    dup = query_one(f"SELECT id FROM {q_table} WHERE asset_tag=%s AND id<>%s", (tag, rid))
    if dup:
        raise HTTPException(status_code=400, detail=f"编号 {tag} 已被其他记录使用")
    cf_json = json.dumps(body.custom_fields or {}, ensure_ascii=False)
    if has_sn:
        execute(
            f"UPDATE {q_table} SET asset_tag=%s, serial_number=%s, custom_fields_json=%s, updated_by=%s WHERE id=%s",
            (tag, sn, cf_json, user["username"], rid),
        )
    else:
        execute(
            f"UPDATE {q_table} SET asset_tag=%s, custom_fields_json=%s, updated_by=%s WHERE id=%s",
            (tag, cf_json, user["username"], rid),
        )
    labels = _merged_labels(module_key)
    after_data = {"asset_tag": tag, "serial_number": sn, "custom_fields": body.custom_fields}
    changes = compute_diff(old, after_data, labels)
    write_log(rid, tag, f"{mod['name']}编辑", user["username"], before_obj=old, after_obj=after_data, scope=module_key, changes=changes)
    row = _attach_custom_fields(query_one(f"SELECT * FROM {q_table} WHERE id=%s", (rid,)))
    if row:
        row.setdefault("serial_number", sn)
        _attach_asset_anchors([row])
    return row


@router.post("/api/ledgers/{module_key}/records/batch-delete")
def api_batch_delete_dyn_records(module_key: str, body: BatchDeleteBody, user: Dict[str, Any] = Depends(require_roles("admin"))):
    mod = _require_module(module_key)
    _reject_builtin_ledger(mod, module_key)
    q_table = quote_ident(mod["table_name"])
    deleted = 0
    for rid in body.ids:
        old = _attach_custom_fields(query_one(f"SELECT * FROM {q_table} WHERE id=%s", (rid,)))
        if not old:
            continue
        execute(f"DELETE FROM {q_table} WHERE id=%s", (rid,))
        write_log(rid, old["asset_tag"], f"{mod['name']}删除", user["username"], before_obj=old, scope=module_key, note="批量勾选删除")
        deleted += 1
    return {"ok": True, "deleted": deleted}


@router.post("/api/ledgers/{module_key}/export")
def api_export_dyn_ledger(module_key: str, _: Dict[str, Any] = Depends(get_current_user)):
    import pandas as pd
    from datetime import datetime
    from app.reports import _style_workbook

    mod = _require_module(module_key)
    _reject_builtin_ledger(mod, module_key)
    q_table = quote_ident(mod["table_name"])
    layout = api_get_layout(module_key, _)
    vis_cols = [c for c in layout if c.get("visible", True)]
    rows = query_all(f"SELECT * FROM {q_table} ORDER BY id DESC")
    for r in rows:
        _attach_custom_fields(r)
    _attach_asset_anchors(rows)
    data = []
    for r in rows:
        cf = r.get("custom_fields") or {}
        row_out = {}
        for c in vis_cols:
            if c.get("is_ref") or str(c.get("key") or "").startswith("ref:"):
                row_out[c["label"]] = resolve_ref_value(r.get("linked_asset"), c.get("ref_key") or c["key"])
            elif c.get("is_custom"):
                row_out[c["label"]] = cf.get(c["field_key"], "")
            elif c["key"] == "asset_tag":
                row_out[c["label"]] = r.get("asset_tag", "")
            elif c["key"] == "serial_number":
                row_out[c["label"]] = r.get("serial_number", "")
        data.append(row_out)
    headers = [c["label"] for c in vis_cols]
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = re.sub(r'[\\/:*?"<>|]+', '_', mod["name"])
    filename = f"local-it_{safe_name}_{ts}.xlsx"
    filepath = REPORTS_DIR / filename
    with pd.ExcelWriter(filepath, engine="openpyxl") as writer:
        df = pd.DataFrame(data, columns=headers) if data else pd.DataFrame(columns=headers)
        df.to_excel(writer, sheet_name=safe_name[:30], index=False)
        _style_workbook(writer)
    return {"filename": filename, "url": f"/api/reports/download/{filename}", "count": len(data)}


@router.get("/api/ledgers/{module_key}/template")
def api_dyn_ledger_template(module_key: str, user: Dict[str, Any] = Depends(get_current_user)):
    import pandas as pd
    from urllib.parse import quote
    from app.reports import _style_workbook

    mod = _require_module(module_key)
    _reject_builtin_ledger(mod, module_key)
    layout = api_get_layout(module_key, user)
    vis_cols = [c for c in layout if c.get("visible", True) and not (c.get("is_ref") or str(c.get("key") or "").startswith("ref:"))]
    headers = [c["label"] for c in vis_cols]
    sample = {}
    for c in vis_cols:
        if c["key"] == "asset_tag":
            sample[c["label"]] = "SAMPLE-001"
        elif c["key"] == "serial_number":
            sample[c["label"]] = "PF3SAMPLE01"
        elif c.get("field_type") == "boolean":
            sample[c["label"]] = "是"
        elif c.get("field_type") == "date":
            sample[c["label"]] = "2026-12-21"
        elif c.get("field_type") == "number":
            sample[c["label"]] = "1"
        elif c.get("field_type") == "select" and c.get("options"):
            sample[c["label"]] = c["options"][0]
        else:
            sample[c["label"]] = f"示例_{c['label']}"
    buf = io.BytesIO()
    safe_name = re.sub(r'[\\/:*?"<>|]+', '_', mod["name"])
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame([sample], columns=headers).to_excel(writer, sheet_name=safe_name[:30], index=False)
        _style_workbook(writer)
    buf.seek(0)
    encoded = quote(f"local-it_{safe_name}_导入模板.xlsx")
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded}"},
    )


MAX_IMPORT_BYTES = 10 * 1024 * 1024


@router.post("/api/ledgers/{module_key}/import")
def api_import_dyn_ledger(
    module_key: str,
    file: UploadFile = File(...),
    user: Dict[str, Any] = Depends(require_roles("admin", "operator")),
):
    import pandas as pd

    mod = _require_module(module_key)
    _reject_builtin_ledger(mod, module_key)
    q_table = quote_ident(mod["table_name"])
    content = file.file.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=400, detail="导入文件不能超过 10 MB")
    fname = (file.filename or "").lower()
    try:
        if fname.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(content), dtype=str)
        else:
            df = pd.read_excel(io.BytesIO(content), dtype=str)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"导入文件解析失败，请检查文件格式是否损坏：{exc}")
    if len(df) > 10000:
        raise HTTPException(status_code=400, detail="单次导入最多支持 10,000 行，请分批导入")
    df = df.fillna("")

    layout = api_get_layout(module_key, user)
    has_sn = "serial_number" in set(existing_columns(mod["table_name"]))
    label_to_col = {}
    primary_label = "固资号 / 编号"
    sn_label = "序列号 (SN)"
    for c in layout:
        label_to_col[c["label"].strip()] = c
        if c["key"] == "asset_tag":
            primary_label = c["label"].strip()
        elif c["key"] == "serial_number":
            sn_label = c["label"].strip()

    def _cell(row_obj: Any, col_name: Any) -> str:
        val = row_obj[col_name]
        if isinstance(val, pd.Series):
            val = val.iloc[0] if len(val) else ""
        return str(val).strip()

    tag_col_candidates = [primary_label, "固资号 / 编号", "编号 / 固资号", "固资号", "资产编号", "编号", "asset_tag"]
    sn_col_candidates = [sn_label, "序列号 (SN)", "序列号(SN)", "序列号", "SN", "sn", "SN码", "serial_number"]
    col_lower_map = {str(c).strip().lower(): c for c in df.columns}

    def _pick_col(candidates: List[str]) -> Optional[Any]:
        for cand in candidates:
            if cand in df.columns:
                return cand
            found = col_lower_map.get(cand.strip().lower())
            if found is not None:
                return found
        return None

    tag_col = _pick_col(tag_col_candidates)
    sn_col = _pick_col(sn_col_candidates)

    created = 0
    updated = 0
    errors: List[str] = []
    for idx, row in df.iterrows():
        raw_tag = _cell(row, tag_col) if tag_col is not None else ""
        raw_sn = _cell(row, sn_col) if sn_col is not None else ""
        raw_tag, raw_sn = _auto_resolve_dyn_anchors(raw_tag, raw_sn)
        if not raw_tag:
            errors.append(f"第 {idx + 2} 行缺少「{primary_label}」（且未通过 SN 匹配到主资产）")
            continue
        cf: Dict[str, Any] = {}
        for col_name in df.columns:
            cname = str(col_name).strip()
            meta = label_to_col.get(cname)
            if meta and meta.get("is_custom"):
                val = _cell(row, col_name)
                if val.endswith(".0") and meta.get("field_type") == "text":
                    val = val[:-2]
                if val != "":
                    cf[meta["field_key"]] = val
        try:
            sel_cols = "id, serial_number, custom_fields_json" if has_sn else "id, custom_fields_json"
            existing = query_one(f"SELECT {sel_cols} FROM {q_table} WHERE asset_tag=%s", (raw_tag,))
            if existing:
                try:
                    old_cf = json.loads(existing.get("custom_fields_json") or "{}")
                except Exception:
                    old_cf = {}
                old_cf.update(cf)
                if has_sn:
                    next_sn = raw_sn or str(existing.get("serial_number") or "")
                    execute(
                        f"UPDATE {q_table} SET serial_number=%s, custom_fields_json=%s, updated_by=%s WHERE id=%s",
                        (next_sn, json.dumps(old_cf, ensure_ascii=False), user["username"], existing["id"]),
                    )
                else:
                    execute(
                        f"UPDATE {q_table} SET custom_fields_json=%s, updated_by=%s WHERE id=%s",
                        (json.dumps(old_cf, ensure_ascii=False), user["username"], existing["id"]),
                    )
                updated += 1
            else:
                cf_json = json.dumps(cf, ensure_ascii=False)
                if has_sn:
                    execute(
                        f"INSERT INTO {q_table} (asset_tag, serial_number, custom_fields_json, updated_by) VALUES (%s, %s, %s, %s)",
                        (raw_tag, raw_sn, cf_json, user["username"]),
                    )
                else:
                    execute(
                        f"INSERT INTO {q_table} (asset_tag, custom_fields_json, updated_by) VALUES (%s, %s, %s)",
                        (raw_tag, cf_json, user["username"]),
                    )
                created += 1
        except Exception as exc:
            errors.append(f"第 {idx + 2} 行 ({raw_tag}): {exc}")

    write_log(None, mod["name"], f"{mod['name']}导入", user["username"], scope=module_key, note=f"新增 {created} 条，更新 {updated} 条，失败 {len(errors)} 条")
    return {"created": created, "updated": updated, "error_count": len(errors), "errors": errors[:20]}
