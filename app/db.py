from contextlib import contextmanager
import json
import os
import queue
import re
from typing import Any, Dict, List, Optional

import pymysql
from pymysql.cursors import DictCursor

from app.auth import hash_password

_IDENT_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


def quote_ident(name: str) -> str:
    """Strictly validate and backtick-quote a MySQL table/column identifier."""
    if not isinstance(name, str) or not _IDENT_RE.match(name):
        raise ValueError(f"Invalid SQL identifier: {name!r}")
    return f"`{name}`"


def _create_raw_conn():
    return pymysql.connect(
        host=os.getenv("DB_HOST", "mariadb"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "local_itam"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "local_itam"),
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=True,
        connect_timeout=10,
        read_timeout=30,
        write_timeout=30,
    )


class _ConnectionPool:
    """Lightweight thread-safe PyMySQL connection pool with health-check."""

    def __init__(self, max_size: int = 12):
        self._pool: queue.LifoQueue = queue.LifoQueue(maxsize=max_size)

    def acquire(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                return _create_raw_conn()
            try:
                conn.ping(reconnect=True)
                return conn
            except Exception:
                try:
                    conn.close()
                except Exception:
                    pass

    def release(self, conn) -> None:
        if conn is None:
            return
        try:
            if not getattr(conn, "open", False):
                return
            self._pool.put_nowait(conn)
        except queue.Full:
            try:
                conn.close()
            except Exception:
                pass


_POOL = _ConnectionPool(max_size=int(os.getenv("DB_POOL_SIZE", "12")))


def get_conn():
    return _POOL.acquire()


def _release_conn(conn) -> None:
    _POOL.release(conn)


def query_all(sql: str, params: Optional[tuple] = None) -> List[Dict[str, Any]]:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if params:
                cur.execute(sql, params)
            else:
                cur.execute(sql)
            return list(cur.fetchall())
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        conn = None
        raise
    finally:
        _release_conn(conn)


def query_one(sql: str, params: Optional[tuple] = None) -> Optional[Dict[str, Any]]:
    rows = query_all(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params: Optional[tuple] = None) -> int:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            if params:
                cur.execute(sql, params)
            else:
                cur.execute(sql)
            return cur.lastrowid
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        conn = None
        raise
    finally:
        _release_conn(conn)


@contextmanager
def transaction():
    """Transactional DB context manager ensuring atomic multi-step updates + audit logs."""
    conn = get_conn()
    broken = False
    try:
        conn.autocommit(False)
        conn.begin()
        with conn.cursor() as cur:
            yield cur
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            broken = True
        raise
    finally:
        if not broken:
            try:
                conn.autocommit(True)
            except Exception:
                broken = True
        if broken:
            try:
                conn.close()
            except Exception:
                pass
            conn = None
        _release_conn(conn)


def _norm_val(v: Any) -> str:
    if v is None:
        return ""
    return str(v).strip()


def compute_diff(
    before_obj: Optional[Dict[str, Any]],
    after_obj: Optional[Dict[str, Any]],
    labels: Dict[str, str],
) -> List[Dict[str, str]]:
    if not before_obj or not after_obj:
        return []
    changes: List[Dict[str, str]] = []
    for k, label in labels.items():
        if k not in after_obj:
            continue
        old_v = _norm_val(before_obj.get(k))
        new_v = _norm_val(after_obj.get(k))
        if old_v != new_v:
            changes.append({"field": label, "old": old_v or "(空)", "new": new_v or "(空)"})
    old_cf = before_obj.get("custom_fields") or {}
    new_cf = after_obj.get("custom_fields") or {}
    if isinstance(old_cf, str):
        try:
            old_cf = json.loads(old_cf) or {}
        except Exception:
            old_cf = {}
    if isinstance(new_cf, str):
        try:
            new_cf = json.loads(new_cf) or {}
        except Exception:
            new_cf = {}
    all_keys = sorted(set(old_cf.keys()) | set(new_cf.keys()))
    for k in all_keys:
        old_v = _norm_val(old_cf.get(k))
        new_v = _norm_val(new_cf.get(k))
        if old_v != new_v:
            changes.append({"field": f"[自定义]{labels.get(k, k)}", "old": old_v or "(空)", "new": new_v or "(空)"})
    return changes


def write_log(
    asset_id: Optional[int],
    asset_tag: str,
    action: str,
    operator: str,
    target_employee: str = "",
    before_obj: Optional[Dict[str, Any]] = None,
    after_obj: Optional[Dict[str, Any]] = None,
    note: str = "",
    scope: str = "asset",
    changes: Optional[List[Dict[str, str]]] = None,
    cur: Any = None,
) -> None:
    if changes and not note:
        note = "；".join(f"{c['field']}: {c['old']} → {c['new']}" for c in changes)[:490]
    sql = """
        INSERT INTO asset_logs
            (scope, asset_id, asset_tag, action, operator, target_employee, before_json, after_json, changes_json, note)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
    params = (
        scope,
        asset_id,
        asset_tag,
        action,
        operator,
        target_employee or "",
        json.dumps(before_obj, ensure_ascii=False, default=str) if before_obj is not None else None,
        json.dumps(after_obj, ensure_ascii=False, default=str) if after_obj is not None else None,
        json.dumps(changes, ensure_ascii=False) if changes else None,
        note or "",
    )
    if cur is not None:
        cur.execute(sql, params)
    else:
        execute(sql, params)


def _ensure_column(cur, table: str, column: str, definition: str) -> None:
    q_table = quote_ident(table)
    q_col = quote_ident(column)
    cur.execute(
        "SELECT COUNT(*) AS cnt FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND COLUMN_NAME=%s",
        (table, column),
    )
    row = cur.fetchone()
    if not row or int(row["cnt"]) == 0:
        cur.execute(f"ALTER TABLE {q_table} ADD COLUMN {q_col} {definition}")


def _record_migration(cur, version: int, description: str) -> None:
    cur.execute(
        "INSERT IGNORE INTO schema_version (version, description) VALUES (%s, %s)",
        (version, description),
    )


def init_db() -> None:
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INT PRIMARY KEY,
                    description VARCHAR(255) NOT NULL DEFAULT '',
                    applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS admin_users (
                    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(64) NOT NULL UNIQUE,
                    password_hash VARCHAR(255) NOT NULL,
                    display_name VARCHAR(100) NOT NULL DEFAULT '',
                    role VARCHAR(32) NOT NULL DEFAULT 'admin',
                    token_version INT NOT NULL DEFAULT 1,
                    is_active TINYINT(1) NOT NULL DEFAULT 1,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS employees (
                    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    employee_no VARCHAR(64) NULL UNIQUE,
                    name VARCHAR(100) NOT NULL,
                    department VARCHAR(120) NOT NULL DEFAULT '',
                    email VARCHAR(160) NOT NULL DEFAULT '',
                    phone VARCHAR(40) NOT NULL DEFAULT '',
                    status VARCHAR(32) NOT NULL DEFAULT '在职',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_emp_name (name),
                    INDEX idx_emp_dept (department)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS assets (
                    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    asset_tag VARCHAR(100) NOT NULL UNIQUE,
                    serial_number VARCHAR(120) NOT NULL DEFAULT '',
                    name VARCHAR(191) NOT NULL DEFAULT '',
                    category VARCHAR(64) NOT NULL DEFAULT '笔记本',
                    brand VARCHAR(64) NOT NULL DEFAULT '',
                    model VARCHAR(120) NOT NULL DEFAULT '',
                    status VARCHAR(32) NOT NULL DEFAULT '在库',
                    employee_id INT UNSIGNED NULL,
                    employee_name VARCHAR(100) NOT NULL DEFAULT '',
                    department VARCHAR(120) NOT NULL DEFAULT '',
                    location VARCHAR(120) NOT NULL DEFAULT '',
                    purchase_date DATE NULL,
                    purchase_cost DECIMAL(14,2) NULL,
                    warranty_months INT NULL,
                    specs VARCHAR(255) NOT NULL DEFAULT '',
                    notes TEXT NULL,
                    last_checkout_at DATETIME NULL,
                    last_checkin_at DATETIME NULL,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_asset_sn (serial_number),
                    INDEX idx_asset_status (status),
                    INDEX idx_asset_dept (department),
                    INDEX idx_asset_emp (employee_name),
                    INDEX idx_asset_loc (location),
                    INDEX idx_asset_cat (category)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS asset_logs (
                    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    asset_id INT UNSIGNED NULL,
                    asset_tag VARCHAR(100) NOT NULL DEFAULT '',
                    action VARCHAR(32) NOT NULL,
                    operator VARCHAR(100) NOT NULL DEFAULT '',
                    target_employee VARCHAR(100) NOT NULL DEFAULT '',
                    before_json TEXT NULL,
                    after_json TEXT NULL,
                    note VARCHAR(500) NOT NULL DEFAULT '',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_log_tag (asset_tag),
                    INDEX idx_log_action (action),
                    INDEX idx_log_time (created_at)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS ledger_modules (
                    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    module_key VARCHAR(64) NOT NULL UNIQUE,
                    name VARCHAR(100) NOT NULL,
                    description VARCHAR(255) NOT NULL DEFAULT '',
                    color VARCHAR(32) NOT NULL DEFAULT '#2563eb',
                    table_name VARCHAR(100) NOT NULL,
                    is_builtin TINYINT(1) NOT NULL DEFAULT 0,
                    visible TINYINT(1) NOT NULL DEFAULT 1,
                    sort_order INT NOT NULL DEFAULT 0,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
            cur.execute("SELECT COUNT(*) AS cnt FROM ledger_modules")
            lm_cnt = cur.fetchone()
            if not lm_cnt or int(lm_cnt["cnt"]) == 0:
                cur.execute(
                    """
                    INSERT INTO ledger_modules (module_key, name, description, color, table_name, is_builtin, visible, sort_order)
                    VALUES
                        ('asset', '资产台账', '常规 IT 设备台账（笔记本/台式机/显示器/外设等）', '#2563eb', 'assets', 1, 1, 0),
                        ('gmp', 'GMP 台账', 'GMP 计算机与实验室仪器合规台账（可选业务台账，支持自由增删）', '#4f46e5', 'gmp_assets', 0, 1, 1)
                    """
                )

            # Migration 4: demote gmp to an optional, deletable business ledger
            cur.execute("SELECT version FROM schema_version WHERE version=4")
            if not cur.fetchone():
                cur.execute("UPDATE ledger_modules SET is_builtin=0 WHERE module_key='gmp'")
                _record_migration(cur, 4, "demote gmp module to optional deletable business ledger")

            # Only initialize/maintain gmp_assets when the optional gmp module is still registered
            cur.execute("SELECT id FROM ledger_modules WHERE module_key='gmp' LIMIT 1")
            has_gmp_mod = bool(cur.fetchone())
            if has_gmp_mod:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS gmp_assets (
                        id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                        asset_tag VARCHAR(100) NOT NULL UNIQUE COMMENT '计算机资产号',
                        serial_number VARCHAR(120) NOT NULL DEFAULT '' COMMENT '计算机序列号',
                        hostname VARCHAR(120) NOT NULL DEFAULT '' COMMENT 'hostname',
                        ip_address VARCHAR(64) NOT NULL DEFAULT '' COMMENT 'ip地址',
                        mac_address VARCHAR(64) NOT NULL DEFAULT '' COMMENT 'MAC地址',
                        model VARCHAR(120) NOT NULL DEFAULT '' COMMENT '计算机型号',
                        location VARCHAR(120) NOT NULL DEFAULT '' COMMENT '基地位置',
                        building VARCHAR(64) NOT NULL DEFAULT '' COMMENT '楼号',
                        room VARCHAR(64) NOT NULL DEFAULT '' COMMENT '房间号',
                        department VARCHAR(120) NOT NULL DEFAULT '' COMMENT '部门',
                        system_owner VARCHAR(100) NOT NULL DEFAULT '' COMMENT 'systemowner',
                        system_owner_name VARCHAR(100) NOT NULL DEFAULT '' COMMENT 'systemowner(姓名)',
                        is_vendor_pc VARCHAR(16) NOT NULL DEFAULT '否' COMMENT '是否供应商电脑',
                        is_gmp VARCHAR(16) NOT NULL DEFAULT '是' COMMENT '是否GMP',
                        instrument_name VARCHAR(191) NOT NULL DEFAULT '' COMMENT '连接仪器名称',
                        instrument_software VARCHAR(255) NOT NULL DEFAULT '' COMMENT '仪器软件名称和版本号',
                        instrument_code VARCHAR(120) NOT NULL DEFAULT '' COMMENT '仪器编号',
                        instrument_asset_tag VARCHAR(120) NOT NULL DEFAULT '' COMMENT '仪器设备资产号',
                        onsite_person VARCHAR(100) NOT NULL DEFAULT '' COMMENT 'onsite人员',
                        security_exception VARCHAR(255) NOT NULL DEFAULT '' COMMENT '安全例外',
                        hide_recycle_bin VARCHAR(16) NOT NULL DEFAULT '否' COMMENT '隐藏回收站',
                        os_name VARCHAR(120) NOT NULL DEFAULT '' COMMENT '系统版本',
                        os_version VARCHAR(120) NOT NULL DEFAULT '' COMMENT '版本号',
                        sep_version VARCHAR(120) NOT NULL DEFAULT '' COMMENT 'sep版本',
                        has_usb_permission VARCHAR(16) NOT NULL DEFAULT '否' COMMENT '是否有usb权限',
                        no_local_admin VARCHAR(16) NOT NULL DEFAULT '是' COMMENT '没有本地管理员权限',
                        anti_delete_enabled VARCHAR(16) NOT NULL DEFAULT '是' COMMENT '设置防删除',
                        sccm_status VARCHAR(64) NOT NULL DEFAULT '' COMMENT 'SCCM状态',
                        notes TEXT NULL COMMENT '备注',
                        updated_by VARCHAR(100) NOT NULL DEFAULT '' COMMENT '更新人',
                        last_modified_by VARCHAR(100) NOT NULL DEFAULT '' COMMENT '最后修改人',
                        last_modified_at DATETIME NULL COMMENT '最后修改时间',
                        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                        INDEX idx_gmp_host (hostname),
                        INDEX idx_gmp_ip (ip_address),
                        INDEX idx_gmp_sn (serial_number),
                        INDEX idx_gmp_dept (department),
                        INDEX idx_gmp_loc (location),
                        INDEX idx_gmp_flag (is_gmp),
                        INDEX idx_gmp_vendor (is_vendor_pc),
                        INDEX idx_gmp_inst (instrument_code),
                        INDEX idx_gmp_owner (system_owner)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS custom_field_defs (
                    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    scope VARCHAR(64) NOT NULL DEFAULT 'asset',
                    field_key VARCHAR(64) NOT NULL,
                    label VARCHAR(100) NOT NULL,
                    field_type VARCHAR(24) NOT NULL DEFAULT 'text',
                    options_json TEXT NULL,
                    sort_order INT NOT NULL DEFAULT 0,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE KEY uk_cf_scope_key (scope, field_key)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
            cur.execute("ALTER TABLE custom_field_defs MODIFY COLUMN scope VARCHAR(64) NOT NULL DEFAULT 'asset'")
            _ensure_column(cur, "custom_field_defs", "categories_json", "TEXT NULL")
            _ensure_column(cur, "assets", "custom_fields_json", "TEXT NULL")
            _ensure_column(cur, "assets", "updated_by", "VARCHAR(100) NOT NULL DEFAULT ''")
            if has_gmp_mod:
                _ensure_column(cur, "gmp_assets", "custom_fields_json", "TEXT NULL")

            # Ensure all existing custom dynamic business ledgers have built-in serial_number anchor column
            cur.execute("SELECT table_name FROM ledger_modules WHERE module_key NOT IN ('asset', 'gmp')")
            for dyn_row in cur.fetchall() or []:
                tbl = str(dyn_row.get("table_name") or "").strip()
                if not tbl:
                    continue
                cur.execute(
                    "SELECT COUNT(*) AS cnt FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s",
                    (tbl,),
                )
                t_exists = cur.fetchone()
                if t_exists and int(t_exists["cnt"]) > 0:
                    _ensure_column(cur, tbl, "serial_number", "VARCHAR(128) NOT NULL DEFAULT ''")

            _ensure_column(cur, "asset_logs", "scope", "VARCHAR(64) NOT NULL DEFAULT 'asset'")
            cur.execute("ALTER TABLE asset_logs MODIFY COLUMN scope VARCHAR(64) NOT NULL DEFAULT 'asset'")
            _ensure_column(cur, "asset_logs", "changes_json", "TEXT NULL")

            _ensure_column(cur, "admin_users", "token_version", "INT NOT NULL DEFAULT 1")
            _ensure_column(cur, "admin_users", "is_active", "TINYINT(1) NOT NULL DEFAULT 1")
            _record_migration(cur, 1, "initial schema")
            _record_migration(cur, 2, "add admin_users.token_version and is_active for session revocation")
            _record_migration(cur, 3, "add custom_field_defs.categories_json for category-scoped fields")
            _record_migration(cur, 5, "add built-in serial_number anchor column to dynamic business ledgers")

            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS maintenance_tickets (
                    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    asset_tag VARCHAR(100) NOT NULL DEFAULT '',
                    issue_desc VARCHAR(500) NOT NULL DEFAULT '',
                    vendor VARCHAR(120) NOT NULL DEFAULT '',
                    cost DECIMAL(12,2) NOT NULL DEFAULT 0.00,
                    status VARCHAR(32) NOT NULL DEFAULT '维修中',
                    reported_by VARCHAR(100) NOT NULL DEFAULT '',
                    notes VARCHAR(500) NOT NULL DEFAULT '',
                    completed_at DATETIME NULL,
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_mt_tag (asset_tag),
                    INDEX idx_mt_status (status)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS loan_records (
                    id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    asset_tag VARCHAR(100) NOT NULL DEFAULT '',
                    borrower VARCHAR(100) NOT NULL DEFAULT '',
                    department VARCHAR(120) NOT NULL DEFAULT '',
                    expected_return_date DATE NULL,
                    actual_return_at DATETIME NULL,
                    status VARCHAR(32) NOT NULL DEFAULT '借用中',
                    operator VARCHAR(100) NOT NULL DEFAULT '',
                    note VARCHAR(500) NOT NULL DEFAULT '',
                    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_ln_tag (asset_tag),
                    INDEX idx_ln_status (status)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )

            cur.execute("SELECT COUNT(*) AS cnt FROM admin_users")
            row = cur.fetchone()
            if not row or int(row["cnt"]) == 0:
                init_user = os.getenv("INIT_ADMIN_USER", "admin")
                init_pass = os.getenv("INIT_ADMIN_PASS", "admin123456")
                cur.execute(
                    "INSERT INTO admin_users (username, password_hash, display_name, role) VALUES (%s, %s, %s, %s)",
                    (init_user, hash_password(init_pass), "系统管理员", "admin"),
                )
    finally:
        _release_conn(conn)
