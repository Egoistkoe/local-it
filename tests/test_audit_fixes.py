import io
import os
import tempfile
import time
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="local_it_audit_test_"))

from fastapi import HTTPException, UploadFile

from app import ai as ai_mod
from app import auth as auth_mod
from app import config as config_mod
from app import reports as reports_mod
from app import services as services_mod
from app.main import favicon
from app.routers import auth as auth_router
from app.routers import ledgers as ledgers_router
from app.routers import settings as settings_router
from app.schemas import BatchDeleteBody, DynRecordBody


class _FakeCursor:
    def __init__(self, fetchone_seq=None, lastrowid=101):
        self.fetchone_seq = list(fetchone_seq or [])
        self.executed = []
        self.lastrowid = lastrowid

    def execute(self, sql, params=None):
        self.executed.append((sql, params))

    def fetchone(self):
        if self.fetchone_seq:
            return self.fetchone_seq.pop(0)
        return None


class TestAuditRemediation(unittest.TestCase):
    # --- P0 & Modularity Tests ---
    def test_builtin_asset_delete_blocked_and_gmp_deletable_when_empty(self):
        asset_mod = {"id": 1, "module_key": "asset", "name": "资产台账", "table_name": "assets", "is_builtin": 1}
        gmp_mod = {"id": 2, "module_key": "gmp", "name": "GMP 台账", "table_name": "gmp_assets", "is_builtin": 0}
        admin_user = {"uid": 1, "username": "admin", "role": "admin"}

        # Core asset ledger must ALWAYS be protected
        with patch.object(ledgers_router, "_require_module", return_value=asset_mod):
            with self.assertRaises(HTTPException) as ctx:
                ledgers_router.api_delete_module("asset", admin_user)
            self.assertEqual(ctx.exception.status_code, 400)

        # Optional GMP module blocked when non-empty, allowed when empty
        with patch.object(ledgers_router, "_require_module", return_value=gmp_mod), \
             patch.object(ledgers_router, "query_one", return_value={"cnt": 3}):
            with self.assertRaises(HTTPException) as ctx2:
                ledgers_router.api_delete_module("gmp", admin_user)
            self.assertEqual(ctx2.exception.status_code, 400)

        with patch.object(ledgers_router, "_require_module", return_value=gmp_mod), \
             patch.object(ledgers_router, "query_one", return_value={"cnt": 0}), \
             patch.object(ledgers_router, "execute") as mock_exec, \
             patch.object(ledgers_router, "load_layouts", return_value={"gmp": []}), \
             patch.object(ledgers_router, "save_layouts"), \
             patch.object(ledgers_router, "write_log"):
            res = ledgers_router.api_delete_module("gmp", admin_user)
            self.assertTrue(res["ok"])
            self.assertEqual(res["deleted"], "gmp")
            self.assertTrue(any("DROP TABLE IF EXISTS `gmp_assets`" in str(c) for c in mock_exec.call_args_list))

    def test_four_core_skeleton_unlocks_department_and_dyn_has_dual_anchors(self):
        self.assertEqual(
            services_mod.ASSET_CORE_LOCKED_KEYS,
            frozenset({"asset_tag", "serial_number", "status", "employee_name"}),
        )
        self.assertNotIn("department", services_mod.ASSET_CORE_LOCKED_KEYS)

        # Dynamic ledger default layout must lock BOTH core anchors (asset_tag + serial_number)
        with patch.object(services_mod, "_get_cf_defs", return_value=[]):
            dyn_defaults = services_mod._default_layout_items("mod_lab_devices")
        keys = [x["key"] for x in dyn_defaults]
        self.assertEqual(keys, ["asset_tag", "serial_number"])
        self.assertTrue(all(x.get("locked") and x.get("lock_role") == "anchor" for x in dyn_defaults))

        # op_checkout_asset succeeds even when department column was dropped from assets
        asset = {"id": 8, "asset_tag": "FA008", "status": "在库", "employee_name": ""}
        fake_cur = _FakeCursor(fetchone_seq=[asset, None, None, dict(asset, status="已领用", employee_name="张三")])

        @contextmanager
        def _fake_tx():
            yield fake_cur

        with patch.object(services_mod, "existing_columns", return_value=["id", "asset_tag", "serial_number", "status", "employee_name"]), \
             patch.object(services_mod, "transaction", _fake_tx), \
             patch.object(services_mod, "write_log"):
            out = services_mod.op_checkout_asset(8, "张三", "IT部", "测试", "admin")
            self.assertEqual(out["status"], "已领用")
        upd_sqls = [sql for sql, _ in fake_cur.executed if "UPDATE assets SET" in sql]
        self.assertTrue(upd_sqls and all("department=" not in s for s in upd_sqls))

    def test_dynamic_ledger_write_endpoints_block_builtin_tables(self):
        asset_mod = {"id": 1, "module_key": "asset", "name": "资产台账", "table_name": "assets", "is_builtin": 1}
        admin_user = {"uid": 1, "username": "admin", "role": "admin"}
        with patch.object(ledgers_router, "_require_module", return_value=asset_mod):
            with self.assertRaises(HTTPException) as ctx1:
                ledgers_router.api_create_dyn_record("asset", DynRecordBody(asset_tag="FA001"), admin_user)
            self.assertEqual(ctx1.exception.status_code, 400)

            with self.assertRaises(HTTPException) as ctx2:
                ledgers_router.api_update_dyn_record("asset", 1, DynRecordBody(asset_tag="FA001"), admin_user)
            self.assertEqual(ctx2.exception.status_code, 400)

            with self.assertRaises(HTTPException) as ctx3:
                ledgers_router.api_batch_delete_dyn_records("asset", BatchDeleteBody(ids=[1]), admin_user)
            self.assertEqual(ctx3.exception.status_code, 400)

        with patch.object(ai_mod, "query_one", return_value=asset_mod):
            ok, msg = ai_mod._run_write_tool(
                "upsert_ledger_record",
                {"module_key": "asset", "asset_tag": "FA001", "fields": {}},
                "admin",
            )
            self.assertFalse(ok)
            self.assertIn("内置", msg)

    def test_update_field_options_preserves_soft_deleted_fields(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_layouts = os.path.join(tmpdir, "table_layouts.json")
            with patch.object(config_mod, "DATA_DIR", config_mod.Path(tmpdir)), \
                 patch.object(config_mod, "LAYOUTS_PATH", config_mod.Path(tmp_layouts)):
                config_mod.save_layouts({
                    "asset": [
                        {"key": "brand", "visible": True, "field_type": "select", "options": ["Lenovo"]},
                        {"key": "notes", "visible": False, "deleted": True},
                    ]
                })
                fake_defaults = [
                    {"key": "asset_tag", "label": "固资号", "group": "基础信息", "visible": True, "field_type": "text", "options": []},
                    {"key": "brand", "label": "品牌", "group": "基础信息", "visible": True, "field_type": "select", "options": ["Lenovo"]},
                    {"key": "notes", "label": "备注", "group": "配置与备注", "visible": True, "field_type": "textarea", "options": []},
                ]
                user = {"uid": 1, "username": "admin", "role": "admin"}
                with patch.object(ledgers_router, "_require_module", return_value={"module_key": "asset"}), \
                     patch.object(ledgers_router, "_default_layout_items", return_value=fake_defaults):
                    res = ledgers_router.api_update_field_options(
                        "asset",
                        ledgers_router.FieldOptionsBody(key="brand", add_option="Apple", enable_select=True),
                        user,
                    )
                    self.assertTrue(res["ok"])
                    self.assertIn("Apple", res["options"])

                    saved = config_mod.load_layouts()["asset"]
                    deleted_entries = [x for x in saved if x.get("key") == "notes" and x.get("deleted")]
                    self.assertEqual(len(deleted_entries), 1, "Soft-deleted field marker must be preserved")

                    effective = ledgers_router.api_get_layout("asset", user)
                    self.assertNotIn("notes", [x["key"] for x in effective])

    def test_report_type_alias_mapping(self):
        self.assertEqual(reports_mod._REPORT_TYPE_ALIASES["all"], "full_ledger")
        self.assertEqual(reports_mod._REPORT_TYPE_ALIASES["weekly"], "weekly_report")
        self.assertEqual(reports_mod._REPORT_TYPE_ALIASES["monthly"], "monthly_report")
        self.assertEqual(reports_mod._REPORT_TYPE_ALIASES["annual"], "annual_report")

    # --- P1 State Machine & Validation Tests ---
    def test_date_and_cost_validators(self):
        self.assertEqual(services_mod.validate_iso_date("2026-12-31"), "2026-12-31")
        self.assertIsNone(services_mod.validate_iso_date(""))
        with self.assertRaises(HTTPException):
            services_mod.validate_iso_date("2026-02-30", "采购日期")
        with self.assertRaises(HTTPException):
            services_mod.validate_iso_date("not-a-date", "预计归还日期")

        self.assertEqual(services_mod.validate_non_negative_cost("120.5"), 120.5)
        with self.assertRaises(HTTPException):
            services_mod.validate_non_negative_cost(-5, "维修费用")
        with self.assertRaises(HTTPException):
            services_mod.validate_non_negative_cost("abc", "维修费用")

    def test_state_machine_blocks_direct_override_of_loan_and_maint(self):
        cur = _FakeCursor(fetchone_seq=[None, None])
        with self.assertRaises(HTTPException):
            services_mod.validate_asset_status_transition(cur, {"asset_tag": "FA01", "status": "借用中"}, "在库")
        with self.assertRaises(HTTPException):
            services_mod.validate_asset_status_transition(cur, {"asset_tag": "FA01", "status": "维修中"}, "在库")
        with self.assertRaises(HTTPException):
            services_mod.validate_asset_status_transition(cur, {"asset_tag": "FA01", "status": "在库"}, "借用中")
        with self.assertRaises(HTTPException):
            services_mod.validate_asset_status_transition(cur, {"asset_tag": "FA01", "status": "在库"}, "维修中")

    def test_maintenance_complete_clears_employee_and_logs_asset_id(self):
        ticket = {"id": 99, "asset_tag": "FA26120113", "status": "维修中", "cost": 0, "vendor": "", "notes": ""}
        asset = {"id": 17, "employee_name": "王强"}
        updated_ticket = dict(ticket, status="已完成")
        fake_cur = _FakeCursor(fetchone_seq=[ticket, asset, updated_ticket])

        @contextmanager
        def _fake_tx():
            yield fake_cur

        log_calls = []
        with patch.object(services_mod, "transaction", _fake_tx), \
             patch.object(services_mod, "write_log", side_effect=lambda *a, **kw: log_calls.append((a, kw))):
            services_mod.op_update_maintenance(99, "已完成", 200, "官方售后", "更换主板", "admin")

        update_sqls = [sql for sql, _ in fake_cur.executed if "UPDATE assets SET" in sql]
        self.assertTrue(any("employee_id=NULL" in s and "employee_name=''" in s for s in update_sqls))
        self.assertEqual(len(log_calls), 1)
        self.assertEqual(log_calls[0][0][0], 17, "write_log must receive asset.id (17), not ticket_id (99)")

    def test_scrap_closes_open_loans_and_maintenance(self):
        asset = {"id": 22, "asset_tag": "FA999", "status": "维修中", "employee_name": "张三"}
        fake_cur = _FakeCursor(fetchone_seq=[asset])

        @contextmanager
        def _fake_tx():
            yield fake_cur

        with patch.object(services_mod, "transaction", _fake_tx), \
             patch.object(services_mod, "write_log"):
            res = services_mod.op_scrap_asset(22, "admin")
            self.assertTrue(res["ok"])

        sqls = [sql for sql, _ in fake_cur.executed]
        self.assertTrue(any("UPDATE loan_records SET status='已归还'" in s for s in sqls))
        self.assertTrue(any("UPDATE maintenance_tickets SET status='无法修复'" in s for s in sqls))

    def test_delete_asset_blocked_when_open_loan_exists(self):
        asset = {"id": 4, "asset_tag": "FA20261229", "status": "借用中", "employee_name": "张三"}
        fake_cur = _FakeCursor(fetchone_seq=[asset, {"id": 1}])

        @contextmanager
        def _fake_tx():
            yield fake_cur

        with patch.object(services_mod, "transaction", _fake_tx):
            with self.assertRaises(HTTPException) as ctx:
                services_mod.op_delete_asset(4, "admin")
            self.assertEqual(ctx.exception.status_code, 400)

    def test_checkin_rejects_in_stock_asset(self):
        asset = {"id": 5, "asset_tag": "FA26120101", "status": "在库", "employee_name": ""}
        fake_cur = _FakeCursor(fetchone_seq=[asset])

        @contextmanager
        def _fake_tx():
            yield fake_cur

        with patch.object(services_mod, "transaction", _fake_tx), \
             patch.object(services_mod, "existing_columns", return_value=["location"]):
            with self.assertRaises(HTTPException) as ctx:
                services_mod.op_checkin_asset(5, "", "在库", "", "admin")
            self.assertEqual(ctx.exception.status_code, 400)

    # --- P1 Security Tests ---
    def test_xff_cannot_bypass_client_ip_without_trusted_proxies(self):
        req = SimpleNamespace(
            client=SimpleNamespace(host="192.168.2.50"),
            headers={"x-forwarded-for": "1.2.3.4"},
        )
        with patch.dict(os.environ, {"TRUSTED_PROXIES": ""}):
            self.assertEqual(auth_router._client_ip(req), "192.168.2.50")
        with patch.dict(os.environ, {"TRUSTED_PROXIES": "192.168.2.0/24"}):
            self.assertEqual(auth_router._client_ip(req), "1.2.3.4")

    def test_rate_limiter_prunes_expired_entries(self):
        limiter = auth_mod.LoginRateLimiter(max_attempts=2, window_seconds=10, lock_seconds=10)
        limiter.record_failure("10.0.0.1", "u1")
        self.assertTrue(len(limiter._failures) > 0)
        limiter.prune_expired(now=time.time() + 30)
        self.assertEqual(len(limiter._failures), 0)
        self.assertEqual(len(limiter._locked_until), 0)

    def test_svg_logo_upload_rejected_and_legacy_svg_sandboxed(self):
        fake_svg = UploadFile(filename="evil.svg", file=io.BytesIO(b"<svg onload=alert(1)></svg>"))
        with self.assertRaises(HTTPException) as ctx:
            settings_router.api_upload_brand_logo(fake_svg, {"role": "admin"})
        self.assertEqual(ctx.exception.status_code, 400)

        with tempfile.TemporaryDirectory() as tmpdir:
            bdir = config_mod.Path(tmpdir)
            (bdir / "logo.svg").write_text("<svg></svg>", encoding="utf-8")
            with patch.object(settings_router, "BRAND_DIR", bdir), \
                 patch.object(settings_router, "load_brand_config", return_value={"logo_filename": "logo.svg"}):
                resp = settings_router.api_serve_brand_logo()
                self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
                self.assertIn("sandbox", resp.headers.get("Content-Security-Policy", ""))

    def test_ai_confirm_enforces_rbac_ttl_and_requester(self):
        ai_mod.PENDING_ACTIONS.clear()
        aid = "act_test_1"
        ai_mod.PENDING_ACTIONS[aid] = {
            "tool_name": "checkin_asset",
            "arguments": {"asset_tag": "FA001"},
            "operator": "op1",
            "requester": "op1",
            "requester_role": "operator",
            "created_at": time.time(),
        }
        # Auditor denied
        ok, _, msg = ai_mod.execute_pending_action(aid, True, approver="aud1", approver_role="auditor")
        self.assertFalse(ok)
        self.assertIn("权限不足", msg)
        # Another operator cannot approve op1's action
        ok, _, msg = ai_mod.execute_pending_action(aid, True, approver="op2", approver_role="operator")
        self.assertFalse(ok)
        self.assertIn("发起人", msg)
        # Expired action rejected
        ai_mod.PENDING_ACTIONS[aid]["created_at"] = time.time() - 700
        ok, _, msg = ai_mod.execute_pending_action(aid, True, approver="admin", approver_role="admin")
        self.assertFalse(ok)
        self.assertIn("失效", msg)

    def test_bearer_token_extraction(self):
        self.assertEqual(auth_mod.extract_bearer_token("Bearer abc.def"), "abc.def")
        self.assertEqual(auth_mod.extract_bearer_token("bearer xyz.123"), "xyz.123")
        self.assertIsNone(auth_mod.extract_bearer_token("Basic dXNlcjpwYXNz"))
        self.assertIsNone(auth_mod.extract_bearer_token(None))

    def test_resolve_master_asset_falls_back_to_sn_when_passed_in_asset_tag(self):
        fake_row = {
            "id": 19,
            "asset_tag": "FA26120115",
            "serial_number": "PF1OLD15",
            "status": "已报废",
            "custom_fields_json": "{}",
        }

        def _fake_qone(sql, params=None):
            if "WHERE asset_tag=%s" in sql:
                return None
            if "serial_number" in sql and params == ("PF1OLD15",):
                return fake_row
            return None

        with patch.object(services_mod, "query_one", side_effect=_fake_qone), \
             patch.object(services_mod, "_resolved_asset_layout", return_value=[]):
            res = services_mod.resolve_master_asset(asset_tag="PF1OLD15")
            self.assertIsNotNone(res)
            self.assertEqual(res["asset_tag"], "FA26120115")
            self.assertEqual(res["match_by"], "serial_number")

    # --- P2 Security & Stability Tests ---
    def test_excel_formula_injection_neutralization(self):
        self.assertEqual(reports_mod.sanitize_excel_value("=CMD|' /C calc'!A0"), "'=CMD|' /C calc'!A0")
        self.assertEqual(reports_mod.sanitize_excel_value("+1+1"), "'+1+1")
        self.assertEqual(reports_mod.sanitize_excel_value("-2+3"), "'-2+3")
        self.assertEqual(reports_mod.sanitize_excel_value("@SUM(A1:A2)"), "'@SUM(A1:A2)")
        self.assertEqual(reports_mod.sanitize_excel_value("ThinkPad X1"), "ThinkPad X1")
        self.assertEqual(reports_mod.sanitize_excel_value(6500), 6500)
        self.assertEqual(reports_mod.sanitize_excel_value(-12.5), -12.5)

    def test_atomic_config_write_leaves_no_tmp_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            p = config_mod.Path(tmpdir) / "brand_config.json"
            config_mod._atomic_write_json(p, {"site_name": "TestCorp"})
            self.assertEqual(config_mod._read_json_file(p)["site_name"], "TestCorp")
            self.assertEqual(list(config_mod.Path(tmpdir).glob("*.tmp")), [])

    def test_favicon_returns_svg(self):
        resp = favicon()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.media_type, "image/svg+xml")


if __name__ == "__main__":
    unittest.main()
