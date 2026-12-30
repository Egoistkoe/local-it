import ssl
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from app.db import execute, query_one


def _parse_server(cfg: Dict[str, Any]):
    from ldap3 import Server, Tls

    url = (cfg.get("server_url") or "").strip()
    if not url:
        raise ValueError("请先填写 AD 域控地址（如 ldaps://dc01.corp.local:636）")
    if "://" not in url:
        url = "ldap://" + url
    parsed = urlparse(url)
    use_ssl = parsed.scheme.lower() == "ldaps"
    host = parsed.hostname or ""
    port = parsed.port or (636 if use_ssl else 389)
    if not host:
        raise ValueError("域控地址格式无效")
    verify_cert = bool(cfg.get("verify_cert", False))
    tls = Tls(validate=ssl.CERT_REQUIRED if verify_cert else ssl.CERT_NONE) if use_ssl else None
    return Server(host, port=port, use_ssl=use_ssl, tls=tls, connect_timeout=8)


def _format_bind_user(username: str, domain: str) -> str:
    u = username.strip()
    if "@" in u or "\\" in u:
        return u
    d = domain.strip().lstrip("@")
    if d:
        return f"{u}@{d}"
    return u


def _clean_short_username(username: str) -> str:
    u = username.strip()
    if "@" in u:
        return u.split("@", 1)[0]
    if "\\" in u:
        return u.split("\\", 1)[1]
    return u


def _entry_val(entry: Any, attr: str) -> str:
    try:
        v = getattr(entry, attr, None)
        if v is None:
            return ""
        val = v.value
        if val is None:
            return ""
        if isinstance(val, list):
            return str(val[0]).strip() if val else ""
        return str(val).strip()
    except Exception:
        return ""


def authenticate_ldap(cfg: Dict[str, Any], username: str, password: str) -> Optional[Dict[str, str]]:
    from ldap3 import Connection, SUBTREE

    if not cfg.get("enabled") or not password:
        return None
    server = _parse_server(cfg)
    domain = (cfg.get("domain") or "").strip()
    bind_user = _format_bind_user(username, domain)
    conn = Connection(server, user=bind_user, password=password, auto_bind=False, receive_timeout=8)
    try:
        if not conn.bind():
            return None
        short_user = _clean_short_username(username)
        display_name = short_user
        email = ""
        dept = ""
        in_operator_group = False
        base_dn = (cfg.get("base_dn") or "").strip()
        op_group_dn = (cfg.get("operator_group_dn") or "").strip()
        if base_dn:
            try:
                safe_u = short_user.replace("\\", "\\5c").replace("(", "\\28").replace(")", "\\29").replace("*", "\\2a")
                conn.search(
                    search_base=base_dn,
                    search_filter=f"(sAMAccountName={safe_u})",
                    search_scope=SUBTREE,
                    attributes=["displayName", "cn", "mail", "department", "memberOf"],
                    size_limit=1,
                )
                if conn.entries:
                    e = conn.entries[0]
                    display_name = _entry_val(e, "displayName") or _entry_val(e, "cn") or short_user
                    email = _entry_val(e, "mail")
                    dept = _entry_val(e, "department")
                    if op_group_dn:
                        # Check direct membership first
                        member_of = getattr(e, "memberOf", None)
                        raw_groups = member_of.values if (member_of is not None and hasattr(member_of, "values")) else []
                        if any(str(g).strip().lower() == op_group_dn.lower() for g in raw_groups):
                            in_operator_group = True
                        else:
                            # Fallback: nested AD group check (LDAP_MATCHING_RULE_IN_CHAIN)
                            try:
                                safe_g = op_group_dn.replace("\\", "\\5c").replace("(", "\\28").replace(")", "\\29").replace("*", "\\2a")
                                conn.search(
                                    search_base=base_dn,
                                    search_filter=f"(&(sAMAccountName={safe_u})(memberOf:1.2.840.113556.1.4.1941:={safe_g}))",
                                    search_scope=SUBTREE,
                                    attributes=["sAMAccountName"],
                                    size_limit=1,
                                )
                                in_operator_group = bool(conn.entries)
                            except Exception:
                                pass
            except Exception:
                pass
        return {
            "username": short_user,
            "display_name": display_name,
            "email": email,
            "department": dept,
            "in_operator_group": in_operator_group,
        }
    finally:
        try:
            conn.unbind()
        except Exception:
            pass


def test_ldap_connection(cfg: Dict[str, Any]) -> Dict[str, Any]:
    from ldap3 import Connection, SUBTREE

    server = _parse_server(cfg)
    bind_dn = (cfg.get("bind_dn") or "").strip()
    bind_pwd = cfg.get("bind_password") or ""
    base_dn = (cfg.get("base_dn") or "").strip()
    if not bind_dn or not bind_pwd:
        raise ValueError("测试连接请先填写只读绑定账号（Bind DN / UPN）和密码")
    user_filter = (cfg.get("user_filter") or "(objectClass=person)").strip()

    conn = Connection(server, user=_format_bind_user(bind_dn, cfg.get("domain") or ""), password=bind_pwd, auto_bind=False, receive_timeout=10)
    try:
        if not conn.bind():
            raise ValueError(f"域控绑定失败：{conn.result.get('description') or conn.result}")
        sample: List[str] = []
        found = 0
        if base_dn:
            conn.search(
                search_base=base_dn,
                search_filter=user_filter,
                search_scope=SUBTREE,
                attributes=["sAMAccountName", "displayName", "cn"],
                size_limit=5,
            )
            found = len(conn.entries)
            for e in conn.entries:
                sample.append(_entry_val(e, "displayName") or _entry_val(e, "sAMAccountName") or _entry_val(e, "cn"))
        return {
            "ok": True,
            "sample_count": found,
            "sample_users": [s for s in sample if s],
        }
    finally:
        try:
            conn.unbind()
        except Exception:
            pass


def sync_ldap_employees(cfg: Dict[str, Any]) -> Dict[str, Any]:
    from ldap3 import Connection, SUBTREE

    server = _parse_server(cfg)
    bind_dn = (cfg.get("bind_dn") or "").strip()
    bind_pwd = cfg.get("bind_password") or ""
    base_dn = (cfg.get("base_dn") or "").strip()
    if not bind_dn or not bind_pwd or not base_dn:
        raise ValueError("请先完整填写域控地址、Base DN、只读绑定账号和密码")
    user_filter = (cfg.get("user_filter") or "(&(objectCategory=person)(objectClass=user))").strip()

    conn = Connection(server, user=_format_bind_user(bind_dn, cfg.get("domain") or ""), password=bind_pwd, auto_bind=False, receive_timeout=15)
    created = 0
    updated = 0
    try:
        if not conn.bind():
            raise ValueError(f"域控绑定失败：{conn.result.get('description') or conn.result}")
        entries = conn.extend.standard.paged_search(
            search_base=base_dn,
            search_filter=user_filter,
            search_scope=SUBTREE,
            attributes=["sAMAccountName", "displayName", "cn", "department", "mail", "telephoneNumber", "employeeID"],
            paged_size=500,
            generator=True,
        )
        for item in entries:
            if item.get("type") != "searchResEntry":
                continue
            attrs = item.get("attributes") or {}
            def _a(k: str) -> str:
                v = attrs.get(k)
                if isinstance(v, list):
                    return str(v[0]).strip() if v else ""
                return str(v).strip() if v is not None else ""

            sam = _a("sAMAccountName")
            name = _a("displayName") or _a("cn") or sam
            if not name:
                continue
            emp_no = _a("employeeID") or sam or None
            dept = _a("department")
            email = _a("mail")
            phone = _a("telephoneNumber")

            existing = None
            if emp_no:
                existing = query_one("SELECT id FROM employees WHERE employee_no=%s", (emp_no,))
            if not existing:
                existing = query_one("SELECT id FROM employees WHERE name=%s AND department=%s", (name, dept))
            if existing:
                execute(
                    "UPDATE employees SET name=%s, department=%s, email=%s, phone=%s, status='在职' WHERE id=%s",
                    (name, dept, email, phone, existing["id"]),
                )
                updated += 1
            else:
                execute(
                    "INSERT INTO employees (employee_no, name, department, email, phone, status) VALUES (%s, %s, %s, %s, %s, '在职')",
                    (emp_no, name, dept, email, phone),
                )
                created += 1
        return {"ok": True, "created": created, "updated": updated}
    finally:
        try:
            conn.unbind()
        except Exception:
            pass
