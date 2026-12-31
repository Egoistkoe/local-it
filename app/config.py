import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
REPORTS_DIR = DATA_DIR / "reports"
AI_CONFIG_PATH = DATA_DIR / "ai_config.json"

_CONFIG_LOCK = threading.RLock()


def _atomic_write_json(path: Path, payload: Any) -> None:
    """Atomically write JSON via temp file + fsync + os.replace under a thread lock."""
    with _CONFIG_LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(payload, ensure_ascii=False, indent=2)
        tmp_path: str = ""
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(path.parent),
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as tf:
                tmp_path = tf.name
                tf.write(raw)
                tf.flush()
                os.fsync(tf.fileno())
            os.replace(tmp_path, path)
        except Exception:
            if tmp_path:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
            raise


def _read_json_file(path: Path) -> Any:
    with _CONFIG_LOCK:
        return json.loads(path.read_text(encoding="utf-8"))


DEFAULT_AI_CONFIG: Dict[str, Any] = {
    "llm_base_url": "",
    "llm_api_key": "",
    "llm_model": "",
    "system_prompt": (
        "你是公司自研 IT 资产管理系统（local-it）的内置智能助手。"
        "你可以通过工具直接查询资产、统计数量、生成全量台账/月度报表/年度报表 Excel，以及协助发起新增/修改/领用/归还操作（写操作需管理员二次确认）。"
        "请用简洁、准确的简体中文回答，数据必须以工具返回为准，禁止编造。"
    ),
    "require_confirm_for_writes": True,
}


def load_ai_config() -> Dict[str, Any]:
    with _CONFIG_LOCK:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if not AI_CONFIG_PATH.exists():
            save_ai_config(DEFAULT_AI_CONFIG)
            return dict(DEFAULT_AI_CONFIG)
        try:
            raw = _read_json_file(AI_CONFIG_PATH)
            merged = dict(DEFAULT_AI_CONFIG)
            if isinstance(raw, dict):
                merged.update(raw)
            return merged
        except Exception:
            return dict(DEFAULT_AI_CONFIG)


def save_ai_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    with _CONFIG_LOCK:
        merged = dict(DEFAULT_AI_CONFIG)
        merged.update(cfg)
        _atomic_write_json(AI_CONFIG_PATH, merged)
        return merged


def mask_ai_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(cfg)
    val = out.get("llm_api_key") or ""
    out["llm_api_key_configured"] = bool(val)
    if val:
        out["llm_api_key"] = val[:4] + "..." + val[-4:] if len(val) > 10 else "******"
    return out


LAYOUTS_PATH = DATA_DIR / "table_layouts.json"


def load_layouts() -> Dict[str, Any]:
    with _CONFIG_LOCK:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if not LAYOUTS_PATH.exists():
            return {}
        try:
            raw = _read_json_file(LAYOUTS_PATH)
            return raw if isinstance(raw, dict) else {}
        except Exception:
            return {}


def save_layouts(layouts: Dict[str, Any]) -> Dict[str, Any]:
    with _CONFIG_LOCK:
        _atomic_write_json(LAYOUTS_PATH, layouts)
        return layouts


LDAP_CONFIG_PATH = DATA_DIR / "ldap_config.json"

DEFAULT_LDAP_CONFIG: Dict[str, Any] = {
    "enabled": False,
    "server_url": "",
    "domain": "",
    "base_dn": "",
    "bind_dn": "",
    "bind_password": "",
    "user_filter": "(&(objectCategory=person)(objectClass=user)(!(userAccountControl:1.2.840.113556.1.4.803:=2)))",
    "operator_group_dn": "",
    "default_role": "none",
    "verify_cert": False,
}


def load_ldap_config() -> Dict[str, Any]:
    with _CONFIG_LOCK:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if not LDAP_CONFIG_PATH.exists():
            save_ldap_config(DEFAULT_LDAP_CONFIG)
            return dict(DEFAULT_LDAP_CONFIG)
        try:
            raw = _read_json_file(LDAP_CONFIG_PATH)
            merged = dict(DEFAULT_LDAP_CONFIG)
            if isinstance(raw, dict):
                merged.update(raw)
            return merged
        except Exception:
            return dict(DEFAULT_LDAP_CONFIG)


def save_ldap_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    with _CONFIG_LOCK:
        merged = dict(DEFAULT_LDAP_CONFIG)
        merged.update(cfg)
        _atomic_write_json(LDAP_CONFIG_PATH, merged)
        return merged


def mask_ldap_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(cfg)
    val = out.get("bind_password") or ""
    out["bind_password_configured"] = bool(val)
    if val:
        out["bind_password"] = "******"
    return out


BRAND_CONFIG_PATH = DATA_DIR / "brand_config.json"
BRAND_DIR = DATA_DIR / "brand"

DEFAULT_BRAND_CONFIG: Dict[str, Any] = {
    "site_name": "local-it",
    "site_subtitle": "企业级轻量 IT 资产台账管理系统",
    "brand_color": "#2563eb",
    "footer_text": "",
    "logo_filename": "",
}


def load_brand_config() -> Dict[str, Any]:
    with _CONFIG_LOCK:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if not BRAND_CONFIG_PATH.exists():
            return dict(DEFAULT_BRAND_CONFIG)
        try:
            raw = _read_json_file(BRAND_CONFIG_PATH)
            merged = dict(DEFAULT_BRAND_CONFIG)
            if isinstance(raw, dict):
                merged.update(raw)
            return merged
        except Exception:
            return dict(DEFAULT_BRAND_CONFIG)


def save_brand_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    with _CONFIG_LOCK:
        merged = dict(DEFAULT_BRAND_CONFIG)
        merged.update(cfg)
        _atomic_write_json(BRAND_CONFIG_PATH, merged)
        return merged
