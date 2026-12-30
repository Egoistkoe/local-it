import json
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.config import BRAND_DIR, load_layouts
from app.db import query_all, query_one, quote_ident
from app.gmp_reports import GMP_FIELD_DEFS, WRITABLE_FIELDS, active_gmp_fields, existing_columns

ASSET_LABELS = {
    "asset_tag": "固资号", "serial_number": "序列号(SN)", "name": "资产名称",
    "category": "分类", "brand": "品牌", "model": "型号", "status": "状态",
    "employee_name": "领用人", "department": "所属部门", "location": "存放位置",
    "purchase_date": "采购日期", "purchase_cost": "采购金额",
    "warranty_months": "保修(月)", "specs": "配置规格", "notes": "备注",
}

# Core columns on `assets` table tightly coupled to checkout/checkin, maintenance, loans, recycle pool & dashboard KPIs.
# Never allow DROP COLUMN or logical deletion; only label/group/order/visibility customization is permitted.
ASSET_CORE_LOCKED_KEYS = frozenset(ASSET_LABELS.keys())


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
        out.append({
            "id": r["id"],
            "scope": r["scope"],
            "field_key": r["field_key"],
            "label": r["label"],
            "field_type": r["field_type"],
            "options": opts,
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
        conds.append("serial_number IN (" + ",".join(["%s"] * len(sns)) + ")")
        params.extend(sns)

    by_tag: Dict[str, Dict[str, Any]] = {}
    by_sn: Dict[str, Dict[str, Any]] = {}
    try:
        matched = query_all(
            f"""
            SELECT id, asset_tag, serial_number, name, category, brand, model, status, employee_name, department, location
            FROM assets
            WHERE {' OR '.join(conds)}
            """,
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
            r["linked_asset"] = {**by_tag[t], "match_by": "asset_tag"}
        elif s and s in by_sn:
            r["linked_asset"] = {**by_sn[s], "match_by": "serial_number"}
        else:
            r["linked_asset"] = None
    return rows


def _merged_labels(scope: str) -> Dict[str, str]:
    labels = dict(ASSET_LABELS if scope == "asset" else GMP_LABELS)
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
            {"key": "asset_tag", "label": "固资号", "group": "基础信息", "is_custom": False, "visible": True, "locked": True, "field_type": "text", "options": []},
            {"key": "serial_number", "label": "序列号(SN)", "group": "基础信息", "is_custom": False, "visible": True, "locked": True, "field_type": "text", "options": []},
            {"key": "name", "label": "资产名称", "group": "基础信息", "is_custom": False, "visible": True, "locked": True, "field_type": "text", "options": []},
            {"key": "category", "label": "分类", "group": "基础信息", "is_custom": False, "visible": True, "locked": True, "field_type": "select", "options": ["笔记本", "台式机", "显示器", "外设", "网络设备", "服务器", "其他"]},
            {"key": "brand", "label": "品牌", "group": "基础信息", "is_custom": False, "visible": True, "locked": True, "field_type": "select", "options": ["Lenovo", "Dell", "HP", "Apple", "华为", "华硕", "微软", "思科", "H3C", "其他"]},
            {"key": "model", "label": "型号", "group": "基础信息", "is_custom": False, "visible": True, "locked": True, "field_type": "text", "options": []},
            {"key": "status", "label": "状态", "group": "基础信息", "is_custom": False, "visible": True, "locked": True, "field_type": "select", "options": ["在库", "已领用", "借用中", "维修中", "已报废"]},
            {"key": "employee_name", "label": "领用人", "group": "归属与位置", "is_custom": False, "visible": True, "locked": True, "field_type": "text", "options": []},
            {"key": "department", "label": "所属部门", "group": "归属与位置", "is_custom": False, "visible": True, "locked": True, "field_type": "select", "options": ["IT部", "研发部", "生产部", "质量部", "行政部", "财务部"]},
            {"key": "location", "label": "存放位置", "group": "归属与位置", "is_custom": False, "visible": True, "locked": True, "field_type": "select", "options": ["IT 仓库", "办公区", "机房", "实验室"]},
            {"key": "purchase_date", "label": "采购日期", "group": "采购与维保", "is_custom": False, "visible": False, "locked": True, "field_type": "date", "options": []},
            {"key": "purchase_cost", "label": "采购金额", "group": "采购与维保", "is_custom": False, "visible": False, "locked": True, "field_type": "number", "options": []},
            {"key": "warranty_months", "label": "保修(月)", "group": "采购与维保", "is_custom": False, "visible": False, "locked": True, "field_type": "number", "options": []},
            {"key": "specs", "label": "配置规格", "group": "配置与备注", "is_custom": False, "visible": True, "locked": True, "field_type": "text", "options": []},
            {"key": "notes", "label": "备注", "group": "配置与备注", "is_custom": False, "visible": True, "locked": True, "field_type": "textarea", "options": []},
        ]
        base = [x for x in all_asset if x["key"] in existing_asset_cols]
    else:
        base = [
            {"key": "asset_tag", "label": "编号 / 固资号", "group": "基础信息", "is_custom": False, "visible": True, "locked": True, "field_type": "text", "options": []},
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
            "field_type": d["field_type"],
            "options": d["options"],
        })
    return base
