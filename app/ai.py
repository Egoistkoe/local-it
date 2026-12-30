import json
import uuid
from typing import Any, Dict, List, Optional, Tuple

from openai import AsyncOpenAI

from app.config import REPORTS_DIR, load_layouts
from app.db import execute, query_all, query_one, quote_ident, write_log
from app.gmp_reports import WRITABLE_FIELDS, existing_columns, export_gmp_excel, get_gmp_stats
from app.reports import _style_workbook, generate_report, get_overview_stats

PENDING_ACTIONS: Dict[str, Dict[str, Any]] = {}

WRITE_TOOLS = {
    "create_asset", "update_asset", "checkout_asset", "checkin_asset",
    "upsert_gmp_record", "upsert_ledger_record", "create_maintenance", "create_loan",
}

AI_TOOLS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_asset_stats",
            "description": "获取 IT 资产总览统计（总数、总金额、按状态/分类/部门分布）。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_assets",
            "description": "按关键词（固资号、序列号、型号、领用人、部门、位置）或状态/分类搜索资产记录（最多返回 30 条）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "搜索关键词，如 FA2110000609、ThinkPad、张三"},
                    "status": {"type": "string", "description": "状态过滤：在库/已领用/维修中/报废/待回收"},
                    "category": {"type": "string", "description": "分类过滤，如 笔记本/台式机/显示器"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_gmp_stats",
            "description": "获取 GMP 计算机台账合规统计（总数、GMP数、供应商电脑数、开放USB数、本地管理员权限情况、SCCM与部门分布）。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_gmp_assets",
            "description": "按关键词（hostname、IP、MAC、计算机资产号、序列号、仪器名称/编号、systemowner、onsite人员、部门等）或合规筛选条件查询 GMP 台账（最多返回 30 条）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string"},
                    "is_gmp": {"type": "string", "description": "是 / 否"},
                    "is_vendor_pc": {"type": "string", "description": "是 / 否"},
                    "has_usb_permission": {"type": "string", "description": "是 / 否"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "export_gmp_excel",
            "description": "导出完整 GMP 计算机台账（含合规汇总页与全部 33 个字段明细）Excel 下载链接。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_recent_logs",
            "description": "查询最近的资产操作日志（入库、领用、归还、编辑等），可按固资号过滤。",
            "parameters": {
                "type": "object",
                "properties": {
                    "asset_tag": {"type": "string", "description": "可选，固资号"},
                    "limit": {"type": "integer", "description": "条数，默认 20"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_excel_report",
            "description": "生成格式化的 Excel (.xlsx) 报表并返回下载链接。类型：full_ledger(全量资产台账)、weekly_report(近7天周报，含新增/维修/借用/审计)、monthly_report(月度报表)、annual_report(年度报表)。",
            "parameters": {
                "type": "object",
                "properties": {
                    "report_type": {"type": "string", "enum": ["full_ledger", "weekly_report", "monthly_report", "annual_report"]},
                    "year": {"type": "integer"},
                    "month": {"type": "integer"},
                },
                "required": ["report_type"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_business_ledgers",
            "description": "列出所有业务台账模块（含 GMP 和全部自定义新建台账）及其记录数与字段定义，写入/查询自定义台账前应先调用此工具了解结构。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_ledger_records",
            "description": "查询指定自定义业务台账中的记录（最多返回 30 条）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "module_key": {"type": "string", "description": "台账模块标识，如 mod_923793"},
                    "keyword": {"type": "string"},
                },
                "required": ["module_key"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "export_ledger_excel",
            "description": "将指定自定义业务台账导出为 Excel (.xlsx) 下载链接。",
            "parameters": {
                "type": "object",
                "properties": {"module_key": {"type": "string"}},
                "required": ["module_key"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_maintenance",
            "description": "查询设备维修记录与汇总统计。",
            "parameters": {"type": "object", "properties": {"status": {"type": "string"}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_loans",
            "description": "查询设备借用记录与逾期统计。",
            "parameters": {"type": "object", "properties": {"status": {"type": "string"}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_recycle",
            "description": "查询待回收池中的资产列表。",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "upsert_gmp_record",
            "description": "[写操作/需人工确认] 新增或按计算机资产号(asset_tag)更新 GMP 台账记录。",
            "parameters": {
                "type": "object",
                "properties": {
                    "asset_tag": {"type": "string", "description": "计算机资产号（必填）"},
                    "fields": {"type": "object", "description": "键值对，如 hostname/ip_address/serial_number/department/system_owner_name/is_gmp/is_vendor_pc/has_usb_permission/no_local_admin/anti_delete_enabled/sccm_status/notes 等"},
                },
                "required": ["asset_tag", "fields"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "upsert_ledger_record",
            "description": "[写操作/需人工确认] 向任意自定义业务台账新增或按编号更新记录。",
            "parameters": {
                "type": "object",
                "properties": {
                    "module_key": {"type": "string", "description": "台账模块标识"},
                    "asset_tag": {"type": "string", "description": "唯一编号 / 固资号"},
                    "fields": {"type": "object", "description": "自定义字段键值（key 为字段标识，如 field_key）"},
                },
                "required": ["module_key", "asset_tag"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_maintenance",
            "description": "[写操作/需人工确认] 登记一条设备维修记录（会自动将对应资产标为维修中）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "asset_tag": {"type": "string"},
                    "issue_desc": {"type": "string"},
                    "vendor": {"type": "string"},
                    "cost": {"type": "number"},
                },
                "required": ["asset_tag", "issue_desc"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_loan",
            "description": "[写操作/需人工确认] 登记一条设备借用记录。",
            "parameters": {
                "type": "object",
                "properties": {
                    "asset_tag": {"type": "string"},
                    "borrower": {"type": "string"},
                    "department": {"type": "string"},
                    "expected_return_date": {"type": "string", "description": "YYYY-MM-DD"},
                    "note": {"type": "string"},
                },
                "required": ["asset_tag", "borrower"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_asset",
            "description": "[写操作/需人工确认] 新增一台 IT 资产。",
            "parameters": {
                "type": "object",
                "properties": {
                    "asset_tag": {"type": "string", "description": "固资号/资产编号（必填，唯一）"},
                    "serial_number": {"type": "string"},
                    "name": {"type": "string"},
                    "category": {"type": "string", "description": "如 笔记本/台式机/显示器/外设"},
                    "brand": {"type": "string"},
                    "model": {"type": "string"},
                    "status": {"type": "string", "description": "默认 在库"},
                    "department": {"type": "string"},
                    "location": {"type": "string"},
                    "purchase_cost": {"type": "number"},
                    "specs": {"type": "string"},
                    "notes": {"type": "string"},
                },
                "required": ["asset_tag"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_asset",
            "description": "[写操作/需人工确认] 按固资号更新资产信息（状态、位置、部门、备注、配置等）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "asset_tag": {"type": "string", "description": "要修改的资产固资号"},
                    "status": {"type": "string"},
                    "department": {"type": "string"},
                    "location": {"type": "string"},
                    "serial_number": {"type": "string"},
                    "specs": {"type": "string"},
                    "notes": {"type": "string"},
                },
                "required": ["asset_tag"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "checkout_asset",
            "description": "[写操作/需人工确认] 将指定固资号的资产领用（签出）给员工。",
            "parameters": {
                "type": "object",
                "properties": {
                    "asset_tag": {"type": "string"},
                    "employee_name": {"type": "string"},
                    "department": {"type": "string"},
                    "note": {"type": "string"},
                },
                "required": ["asset_tag", "employee_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "checkin_asset",
            "description": "[写操作/需人工确认] 将指定固资号的资产归还（签入）到库。",
            "parameters": {
                "type": "object",
                "properties": {
                    "asset_tag": {"type": "string"},
                    "location": {"type": "string"},
                    "note": {"type": "string"},
                },
                "required": ["asset_tag"],
            },
        },
    },
]


def _make_client(cfg: Dict[str, Any]) -> AsyncOpenAI:
    base_url = (cfg.get("llm_base_url") or "").strip()
    api_key = (cfg.get("llm_api_key") or "").strip() or "EMPTY"
    if not base_url:
        raise ValueError("请先在 AI 设置中填写大模型 API Base URL。")
    return AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=60.0)


async def test_llm(cfg: Dict[str, Any]) -> Dict[str, Any]:
    model = (cfg.get("llm_model") or "").strip()
    if not model:
        raise ValueError("请先填写模型名称。")
    client = _make_client(cfg)
    resp = await client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": "请只回复：OK"}],
        max_tokens=16,
    )
    return {"ok": True, "model": model, "reply": (resp.choices[0].message.content or "").strip()}


def _run_write_tool(tool_name: str, args: Dict[str, Any], operator: str) -> Tuple[bool, str]:
    tag = (args.get("asset_tag") or "").strip()
    if not tag:
        return False, "缺少编号 / 固资号 (asset_tag)"

    if tool_name == "upsert_gmp_record":
        fields = args.get("fields") or {}
        if not isinstance(fields, dict):
            return False, "fields 必须为对象"
        active_cols = set(existing_columns("gmp_assets"))
        valid = {k: str(v).strip() for k, v in fields.items() if k in WRITABLE_FIELDS and k in active_cols and k != "asset_tag"}
        old = query_one("SELECT * FROM gmp_assets WHERE asset_tag=%s", (tag,))
        if old:
            if valid:
                sets = ", ".join(f"`{k}`=%s" for k in valid.keys())
                execute(f"UPDATE gmp_assets SET {sets}, updated_by=%s, last_modified_by=%s, last_modified_at=NOW() WHERE id=%s", tuple(list(valid.values()) + [operator, operator, old["id"]]))
            write_log(old["id"], tag, "GMP编辑", operator, scope="gmp", note="AI 助手更新 GMP 记录")
            return True, f"已更新 GMP 记录 {tag}"
        else:
            cols = ["asset_tag"] + list(valid.keys()) + ["updated_by", "last_modified_by"]
            vals = [tag] + list(valid.values()) + [operator, operator]
            ph = ", ".join(["%s"] * len(vals))
            gid = execute(f"INSERT INTO gmp_assets ({', '.join(cols)}, last_modified_at) VALUES ({ph}, NOW())", tuple(vals))
            write_log(gid, tag, "GMP新增", operator, scope="gmp", note="AI 助手新增 GMP 记录")
            return True, f"已新增 GMP 记录 {tag}"

    if tool_name == "upsert_ledger_record":
        mod_key = (args.get("module_key") or "").strip()
        mod = query_one("SELECT * FROM ledger_modules WHERE module_key=%s", (mod_key,))
        if not mod:
            return False, f"未找到台账模块 {mod_key}"
        q_table = quote_ident(mod["table_name"])
        fields = args.get("fields") or {}
        if not isinstance(fields, dict):
            fields = {}
        old = query_one(f"SELECT id, custom_fields_json FROM {q_table} WHERE asset_tag=%s", (tag,))
        if old:
            try:
                cur_cf = json.loads(old.get("custom_fields_json") or "{}")
            except Exception:
                cur_cf = {}
            cur_cf.update({k: str(v).strip() for k, v in fields.items()})
            execute(f"UPDATE {q_table} SET custom_fields_json=%s, updated_by=%s WHERE id=%s", (json.dumps(cur_cf, ensure_ascii=False), operator, old["id"]))
            write_log(old["id"], tag, f"{mod['name']}编辑", operator, scope=mod_key, note="AI 助手更新")
            return True, f"已更新「{mod['name']}」记录 {tag}"
        rid = execute(f"INSERT INTO {q_table} (asset_tag, custom_fields_json, updated_by) VALUES (%s, %s, %s)", (tag, json.dumps({k: str(v).strip() for k, v in fields.items()}, ensure_ascii=False), operator))
        write_log(rid, tag, f"{mod['name']}新增", operator, scope=mod_key, note="AI 助手新增")
        return True, f"已新增「{mod['name']}」记录 {tag}"

    if tool_name == "create_maintenance":
        issue = (args.get("issue_desc") or "").strip()
        if not issue:
            return False, "缺少故障描述 (issue_desc)"
        mid = execute(
            "INSERT INTO maintenance_tickets (asset_tag, issue_desc, vendor, cost, status, reported_by) VALUES (%s, %s, %s, %s, '维修中', %s)",
            (tag, issue, str(args.get("vendor") or "").strip(), float(args.get("cost") or 0), operator),
        )
        try:
            a = query_one("SELECT id FROM assets WHERE asset_tag=%s", (tag,))
            if a:
                execute("UPDATE assets SET status='维修中', updated_by=%s WHERE id=%s", (operator, a["id"]))
        except Exception:
            pass
        write_log(mid, tag, "登记维修", operator, scope="asset", note=f"AI 助手登记：{issue}")
        return True, f"已登记维修单：{tag}（{issue}）"

    if tool_name == "create_loan":
        borrower = (args.get("borrower") or "").strip()
        if not borrower:
            return False, "缺少借用人 (borrower)"
        due = (args.get("expected_return_date") or "").strip()[:10] or None
        lid = execute(
            "INSERT INTO loan_records (asset_tag, borrower, department, expected_return_date, status, operator, note) VALUES (%s, %s, %s, %s, '借用中', %s, %s)",
            (tag, borrower, str(args.get("department") or "").strip(), due, operator, str(args.get("note") or "").strip()),
        )
        try:
            a = query_one("SELECT id FROM assets WHERE asset_tag=%s", (tag,))
            if a:
                execute("UPDATE assets SET status='借用中', employee_name=%s, department=%s, last_checkout_at=NOW(), updated_by=%s WHERE id=%s", (borrower, str(args.get("department") or "").strip(), operator, a["id"]))
        except Exception:
            pass
        write_log(lid, tag, "借用登记", operator, borrower, scope="asset", note="AI 助手登记借用")
        return True, f"已登记借用：{tag} → {borrower}"

    if tool_name == "create_asset":
        if query_one("SELECT id FROM assets WHERE asset_tag=%s", (tag,)):
            return False, f"固资号 {tag} 已存在"
        cols = set(existing_columns("assets"))
        cand = {
            "asset_tag": tag,
            "serial_number": str(args.get("serial_number") or "").strip(),
            "name": str(args.get("name") or args.get("model") or tag).strip(),
            "category": str(args.get("category") or "笔记本").strip(),
            "brand": str(args.get("brand") or "").strip(),
            "model": str(args.get("model") or "").strip(),
            "status": str(args.get("status") or "在库").strip(),
            "department": str(args.get("department") or "").strip(),
            "location": str(args.get("location") or "").strip(),
            "purchase_cost": args.get("purchase_cost"),
            "specs": str(args.get("specs") or "").strip(),
            "notes": str(args.get("notes") or "").strip(),
        }
        ins_cols = [c for c in cand.keys() if c in cols]
        ins_vals = [cand[c] for c in ins_cols]
        if "custom_fields_json" in cols:
            cf_obj = args.get("custom_fields") if isinstance(args.get("custom_fields"), dict) else {}
            ins_cols.append("custom_fields_json")
            ins_vals.append(json.dumps(cf_obj, ensure_ascii=False))
        col_sql = ", ".join(quote_ident(c) for c in ins_cols)
        ph_sql = ", ".join(["%s"] * len(ins_cols))
        aid = execute(f"INSERT INTO assets ({col_sql}) VALUES ({ph_sql})", tuple(ins_vals))
        write_log(aid, tag, "入库", operator, after_obj=args, note="AI 助手创建")
        return True, f"已创建资产 {tag}"

    row = query_one("SELECT * FROM assets WHERE asset_tag=%s", (tag,))
    if not row:
        return False, f"未找到固资号 {tag}"

    if tool_name == "update_asset":
        cols = set(existing_columns("assets"))
        fields = [f for f in ("status", "department", "location", "serial_number", "specs", "notes", "name", "brand", "model", "category") if f in cols]
        updates = []
        vals = []
        for f in fields:
            if f in args and args[f] is not None:
                updates.append(f"{quote_ident(f)}=%s")
                vals.append(args[f])
        if isinstance(args.get("custom_fields"), dict) and "custom_fields_json" in cols:
            try:
                cur_cf = json.loads(row.get("custom_fields_json") or "{}")
            except Exception:
                cur_cf = {}
            cur_cf.update({str(k): str(v).strip() for k, v in args["custom_fields"].items()})
            updates.append("custom_fields_json=%s")
            vals.append(json.dumps(cur_cf, ensure_ascii=False))
        if not updates:
            return False, "未提供要修改的字段"
        vals.append(row["id"])
        execute(f"UPDATE assets SET {', '.join(updates)} WHERE id=%s", tuple(vals))
        write_log(row["id"], tag, "编辑", operator, before_obj=row, after_obj=args, note="AI 助手修改")
        return True, f"已更新资产 {tag}"

    if tool_name == "checkout_asset":
        emp = (args.get("employee_name") or "").strip()
        dept = (args.get("department") or row.get("department") or "").strip()
        execute(
            "UPDATE assets SET status='已领用', employee_name=%s, department=%s, last_checkout_at=NOW() WHERE id=%s",
            (emp, dept, row["id"]),
        )
        write_log(row["id"], tag, "领用", operator, target_employee=emp, note=args.get("note", "AI 助手签出"))
        return True, f"已将 {tag} 签出给 {emp}"

    if tool_name == "checkin_asset":
        cols = set(existing_columns("assets"))
        if "location" in cols:
            loc = (args.get("location") or row.get("location") or "").strip()
            execute(
                "UPDATE assets SET status='在库', employee_id=NULL, employee_name='', location=%s, last_checkin_at=NOW() WHERE id=%s",
                (loc, row["id"]),
            )
        else:
            execute(
                "UPDATE assets SET status='在库', employee_id=NULL, employee_name='', last_checkin_at=NOW() WHERE id=%s",
                (row["id"],),
            )
        write_log(row["id"], tag, "归还", operator, target_employee=row.get("employee_name", ""), note=args.get("note", "AI 助手归还"))
        return True, f"已将 {tag} 归还入库"

    return False, f"未知写工具: {tool_name}"


async def run_chat(cfg: Dict[str, Any], history: List[Dict[str, str]], message: str, operator: str, user_role: str = "admin") -> Dict[str, Any]:
    model = (cfg.get("llm_model") or "").strip()
    if not model:
        raise ValueError("尚未配置模型名称，请点击「AI 设置」填写。")
    client = _make_client(cfg)
    avail_tools = [t for t in AI_TOOLS if not (user_role == "auditor" and t["function"]["name"] in WRITE_TOOLS)]
    sys_prompt = cfg.get("system_prompt", "")
    if user_role == "auditor":
        sys_prompt += "\n[当前用户为只读合规审计员，仅允许查询、统计和导出报表，不允许任何写入操作。]"
    messages: List[Dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
    for h in history[-12:]:
        if h.get("role") in ("user", "assistant") and isinstance(h.get("content"), str):
            messages.append({"role": h["role"], "content": h["content"]})
    messages.append({"role": "user", "content": message})

    pending_actions: List[Dict[str, Any]] = []
    downloads: List[Dict[str, str]] = []
    tool_logs: List[Dict[str, Any]] = []
    require_confirm = bool(cfg.get("require_confirm_for_writes", True))

    for _ in range(6):
        resp = await client.chat.completions.create(
            model=model,
            messages=messages,
            tools=avail_tools,
            tool_choice="auto",
        )
        msg = resp.choices[0].message
        tool_calls = msg.tool_calls or []
        if not tool_calls:
            return {
                "reply": (msg.content or "").strip() or "（模型未返回内容）",
                "pending_actions": pending_actions,
                "downloads": downloads,
                "tool_logs": tool_logs,
            }

        messages.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {"id": tc.id, "type": "function", "function": {"name": tc.function.name, "arguments": tc.function.arguments or "{}"}}
                for tc in tool_calls
            ],
        })

        for tc in tool_calls:
            fn = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except Exception:
                args = {}

            if fn == "get_asset_stats":
                out = json.dumps(get_overview_stats(), ensure_ascii=False)
                tool_logs.append({"tool": fn, "ok": True})
            elif fn == "search_assets":
                cols = set(existing_columns("assets"))
                conds = []
                params: List[Any] = []
                kw = (args.get("keyword") or "").strip()
                if kw:
                    like = f"%{kw}%"
                    scols = [c for c in ("asset_tag", "serial_number", "model", "name", "employee_name", "department", "location", "custom_fields_json") if c in cols]
                    if scols:
                        conds.append("(" + " OR ".join(f"{quote_ident(c)} LIKE %s" for c in scols) + ")")
                        params.extend([like] * len(scols))
                if args.get("status") and "status" in cols:
                    conds.append("status=%s")
                    params.append(args["status"])
                if args.get("category") and "category" in cols:
                    conds.append("category=%s")
                    params.append(args["category"])
                where = ("WHERE " + " AND ".join(conds)) if conds else ""
                sel_cols = [c for c in ("asset_tag", "serial_number", "name", "model", "category", "status", "employee_name", "department", "location", "purchase_cost", "custom_fields_json") if c in cols]
                rows = query_all(
                    f"SELECT {', '.join(quote_ident(c) for c in sel_cols)} FROM assets {where} ORDER BY id DESC LIMIT 30",
                    tuple(params) if params else None,
                )
                out = json.dumps(rows, ensure_ascii=False, default=str)
                tool_logs.append({"tool": fn, "ok": True})
            elif fn == "get_gmp_stats":
                out = json.dumps(get_gmp_stats(), ensure_ascii=False)
                tool_logs.append({"tool": fn, "ok": True})
            elif fn == "search_gmp_assets":
                conds = []
                params = []
                kw = (args.get("keyword") or "").strip()
                if kw:
                    like = f"%{kw}%"
                    cols = ["hostname", "ip_address", "mac_address", "asset_tag", "serial_number", "model", "department", "location", "system_owner", "system_owner_name", "instrument_name", "instrument_code", "onsite_person"]
                    conds.append("(" + " OR ".join(f"{c} LIKE %s" for c in cols) + ")")
                    params.extend([like] * len(cols))
                for k in ("is_gmp", "is_vendor_pc", "has_usb_permission"):
                    if args.get(k):
                        conds.append(f"{k}=%s")
                        params.append(args[k])
                where = ("WHERE " + " AND ".join(conds)) if conds else ""
                rows = query_all(
                    f"SELECT hostname, ip_address, asset_tag, serial_number, model, location, building, room, department, system_owner_name, is_vendor_pc, is_gmp, instrument_name, instrument_code, onsite_person, has_usb_permission, no_local_admin, anti_delete_enabled, sccm_status, sep_version FROM gmp_assets {where} ORDER BY id DESC LIMIT 30",
                    tuple(params) if params else None,
                )
                out = json.dumps(rows, ensure_ascii=False, default=str)
                tool_logs.append({"tool": fn, "ok": True})
            elif fn == "export_gmp_excel":
                res = export_gmp_excel()
                downloads.append(res)
                out = json.dumps(res, ensure_ascii=False)
                tool_logs.append({"tool": fn, "ok": True})
            elif fn == "list_business_ledgers":
                mods = query_all("SELECT module_key, name, description, table_name FROM ledger_modules WHERE module_key<>'asset' ORDER BY sort_order ASC, id ASC")
                for m in mods:
                    try:
                        m["record_count"] = int((query_one(f"SELECT COUNT(*) AS cnt FROM `{m['table_name']}`") or {}).get("cnt") or 0)
                    except Exception:
                        m["record_count"] = 0
                    m["custom_fields"] = query_all("SELECT field_key, label, field_type FROM custom_field_defs WHERE scope=%s ORDER BY sort_order ASC, id ASC", (m["module_key"],))
                    m.pop("table_name", None)
                out = json.dumps(mods, ensure_ascii=False, default=str)
                tool_logs.append({"tool": fn, "ok": True})
            elif fn == "search_ledger_records":
                mod_key = (args.get("module_key") or "").strip()
                mod = query_one("SELECT * FROM ledger_modules WHERE module_key=%s", (mod_key,))
                if not mod:
                    out = json.dumps({"error": f"未找到台账模块 {mod_key}"}, ensure_ascii=False)
                else:
                    kw = (args.get("keyword") or "").strip()
                    if kw:
                        like = f"%{kw}%"
                        rows = query_all(f"SELECT asset_tag, custom_fields_json, updated_at FROM `{mod['table_name']}` WHERE asset_tag LIKE %s OR custom_fields_json LIKE %s ORDER BY id DESC LIMIT 30", (like, like))
                    else:
                        rows = query_all(f"SELECT asset_tag, custom_fields_json, updated_at FROM `{mod['table_name']}` ORDER BY id DESC LIMIT 30")
                    out = json.dumps(rows, ensure_ascii=False, default=str)
                tool_logs.append({"tool": fn, "ok": True})
            elif fn == "export_ledger_excel":
                import re
                from datetime import datetime
                import pandas as pd
                mod_key = (args.get("module_key") or "").strip()
                mod = query_one("SELECT * FROM ledger_modules WHERE module_key=%s", (mod_key,))
                if not mod:
                    out = json.dumps({"error": f"未找到台账模块 {mod_key}"}, ensure_ascii=False)
                else:
                    cf_defs = query_all("SELECT field_key, label FROM custom_field_defs WHERE scope=%s ORDER BY sort_order ASC, id ASC", (mod_key,))
                    rows = query_all(f"SELECT asset_tag, custom_fields_json FROM `{mod['table_name']}` ORDER BY id DESC")
                    data = []
                    for r in rows:
                        try:
                            cf = json.loads(r.get("custom_fields_json") or "{}")
                        except Exception:
                            cf = {}
                        row_out = {"编号 / 固资号": r["asset_tag"]}
                        for d in cf_defs:
                            row_out[d["label"]] = cf.get(d["field_key"], "")
                        data.append(row_out)
                    headers = ["编号 / 固资号"] + [d["label"] for d in cf_defs]
                    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
                    safe_name = re.sub(r'[\\/:*?"<>|]+', '_', mod["name"])
                    filename = f"local-it_{safe_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
                    with pd.ExcelWriter(REPORTS_DIR / filename, engine="openpyxl") as writer:
                        (pd.DataFrame(data, columns=headers) if data else pd.DataFrame(columns=headers)).to_excel(writer, sheet_name=safe_name[:30], index=False)
                        _style_workbook(writer)
                    res = {"title": f"{mod['name']}导出", "filename": filename, "url": f"/api/reports/download/{filename}", "summary": f"共导出 {len(data)} 条记录。"}
                    downloads.append(res)
                    out = json.dumps(res, ensure_ascii=False)
                tool_logs.append({"tool": fn, "ok": True})
            elif fn == "list_maintenance":
                st = (args.get("status") or "").strip()
                rows = query_all("SELECT asset_tag, issue_desc, vendor, cost, status, reported_by, created_at FROM maintenance_tickets" + (" WHERE status=%s" if st else "") + " ORDER BY id DESC LIMIT 30", (st,) if st else None)
                out = json.dumps(rows, ensure_ascii=False, default=str)
                tool_logs.append({"tool": fn, "ok": True})
            elif fn == "list_loans":
                st = (args.get("status") or "").strip()
                rows = query_all("SELECT asset_tag, borrower, department, expected_return_date, status, operator, created_at FROM loan_records" + (" WHERE status=%s" if st else "") + " ORDER BY id DESC LIMIT 30", (st,) if st else None)
                out = json.dumps(rows, ensure_ascii=False, default=str)
                tool_logs.append({"tool": fn, "ok": True})
            elif fn == "list_recycle":
                cols = set(existing_columns("assets"))
                sel_cols = [c for c in ("asset_tag", "serial_number", "category", "model", "employee_name", "department", "location") if c in cols]
                rows = query_all(f"SELECT {', '.join(quote_ident(c) for c in sel_cols)} FROM assets WHERE status='待回收' ORDER BY id DESC LIMIT 30")
                out = json.dumps(rows, ensure_ascii=False, default=str)
                tool_logs.append({"tool": fn, "ok": True})
            elif fn == "get_recent_logs":
                limit = min(max(int(args.get("limit") or 20), 1), 50)
                tag = (args.get("asset_tag") or "").strip()
                if tag:
                    rows = query_all("SELECT asset_tag, action, operator, target_employee, note, created_at FROM asset_logs WHERE asset_tag=%s ORDER BY id DESC LIMIT %s", (tag, limit))
                else:
                    rows = query_all("SELECT asset_tag, action, operator, target_employee, note, created_at FROM asset_logs ORDER BY id DESC LIMIT %s", (limit,))
                out = json.dumps(rows, ensure_ascii=False, default=str)
                tool_logs.append({"tool": fn, "ok": True})
            elif fn == "generate_excel_report":
                res = generate_report(args.get("report_type", "full_ledger"), args.get("year"), args.get("month"))
                downloads.append({
                    "title": res["title"],
                    "filename": res["filename"],
                    "url": f"/api/reports/download/{res['filename']}",
                    "summary": res["summary"],
                })
                out = json.dumps(res, ensure_ascii=False)
                tool_logs.append({"tool": fn, "ok": True})
            elif fn in WRITE_TOOLS:
                if require_confirm:
                    aid = uuid.uuid4().hex
                    PENDING_ACTIONS[aid] = {"tool_name": fn, "arguments": args, "operator": operator}
                    pending_actions.append({"action_id": aid, "tool_name": fn, "arguments": args})
                    out = json.dumps({"status": "pending_confirmation", "message": f"写操作 {fn} 已等待管理员确认。"}, ensure_ascii=False)
                    tool_logs.append({"tool": fn, "ok": True})
                else:
                    ok, msg_txt = _run_write_tool(fn, args, operator)
                    out = json.dumps({"ok": ok, "message": msg_txt}, ensure_ascii=False)
                    tool_logs.append({"tool": fn, "ok": ok})
            else:
                out = json.dumps({"error": f"未知工具 {fn}"}, ensure_ascii=False)
                tool_logs.append({"tool": fn, "ok": False})

            messages.append({"role": "tool", "tool_call_id": tc.id, "content": out[:12000]})

    return {
        "reply": "已完成查询与工具调用。",
        "pending_actions": pending_actions,
        "downloads": downloads,
        "tool_logs": tool_logs,
    }


def execute_pending_action(action_id: str, approve: bool) -> Tuple[bool, str, str]:
    item = PENDING_ACTIONS.pop(action_id, None)
    if not item:
        return False, "", "该操作已失效或已处理。"
    if not approve:
        return True, item["tool_name"], f"已取消操作：{item['tool_name']}"
    ok, msg = _run_write_tool(item["tool_name"], item["arguments"], item["operator"])
    return ok, item["tool_name"], msg
