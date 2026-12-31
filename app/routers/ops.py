from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Query

from app.auth import get_current_user, require_roles
from app.db import query_all, query_one
from app.schemas import LoanBody, MaintenanceBody, MaintenanceUpdateBody
from app.services import (
    op_create_loan, op_create_maintenance, op_delete_loan, op_delete_maintenance,
    op_recover_asset, op_return_loan, op_scrap_asset, op_update_maintenance,
)

router = APIRouter()

@router.get("/api/maintenance")
def list_maintenance(
    q: str = Query(default=""),
    status: str = Query(default=""),
    _: Dict[str, Any] = Depends(get_current_user),
):
    conds: List[str] = []
    params: List[Any] = []
    if q.strip():
        like = f"%{q.strip()}%"
        conds.append("(asset_tag LIKE %s OR issue_desc LIKE %s OR vendor LIKE %s OR reported_by LIKE %s)")
        params.extend([like] * 4)
    if status.strip():
        conds.append("status=%s")
        params.append(status.strip())
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    rows = query_all(
        f"SELECT * FROM maintenance_tickets {where} ORDER BY id DESC LIMIT 300",
        tuple(params) if params else None,
    )
    sum_row = query_one(
        """
        SELECT
            SUM(CASE WHEN status='待处理' THEN 1 ELSE 0 END) AS pending_cnt,
            SUM(CASE WHEN status='维修中' THEN 1 ELSE 0 END) AS active_cnt,
            SUM(CASE WHEN status='已完成' THEN 1 ELSE 0 END) AS done_cnt,
            COALESCE(SUM(cost), 0) AS total_cost
        FROM maintenance_tickets
        """
    ) or {}
    return {
        "items": rows,
        "stats": {
            "pending": int(sum_row.get("pending_cnt") or 0),
            "active": int(sum_row.get("active_cnt") or 0),
            "done": int(sum_row.get("done_cnt") or 0),
            "total_cost": round(float(sum_row.get("total_cost") or 0), 2),
        },
    }


@router.post("/api/maintenance")
def create_maintenance(body: MaintenanceBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    return op_create_maintenance(
        body.asset_tag, body.issue_desc, body.vendor, body.cost, body.status, body.notes, user["username"]
    )


@router.put("/api/maintenance/{ticket_id}")
def update_maintenance(ticket_id: int, body: MaintenanceUpdateBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    return op_update_maintenance(ticket_id, body.status, body.cost, body.vendor, body.notes, user["username"])


@router.delete("/api/maintenance/{ticket_id}")
def delete_maintenance(ticket_id: int, user: Dict[str, Any] = Depends(require_roles("admin"))):
    return op_delete_maintenance(ticket_id, user["username"])


@router.get("/api/loans")
def list_loans(
    q: str = Query(default=""),
    status: str = Query(default=""),
    _: Dict[str, Any] = Depends(get_current_user),
):
    conds: List[str] = []
    params: List[Any] = []
    if q.strip():
        like = f"%{q.strip()}%"
        conds.append("(asset_tag LIKE %s OR borrower LIKE %s OR department LIKE %s OR note LIKE %s)")
        params.extend([like] * 4)
    if status.strip():
        conds.append("status=%s")
        params.append(status.strip())
    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    rows = query_all(
        f"SELECT * FROM loan_records {where} ORDER BY id DESC LIMIT 300",
        tuple(params) if params else None,
    )
    sum_row = query_one(
        """
        SELECT
            SUM(CASE WHEN status='借用中' THEN 1 ELSE 0 END) AS active_cnt,
            SUM(CASE WHEN status='借用中' AND expected_return_date IS NOT NULL AND expected_return_date < CURDATE() THEN 1 ELSE 0 END) AS overdue_cnt,
            SUM(CASE WHEN status='已归还' THEN 1 ELSE 0 END) AS returned_cnt
        FROM loan_records
        """
    ) or {}
    return {
        "items": rows,
        "stats": {
            "active": int(sum_row.get("active_cnt") or 0),
            "overdue": int(sum_row.get("overdue_cnt") or 0),
            "returned": int(sum_row.get("returned_cnt") or 0),
        },
    }


@router.post("/api/loans")
def create_loan(body: LoanBody, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    return op_create_loan(
        body.asset_tag, body.borrower, body.department, body.expected_return_date, body.note, user["username"]
    )


@router.post("/api/loans/{loan_id}/return")
def return_loan(loan_id: int, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    return op_return_loan(loan_id, user["username"])


@router.delete("/api/loans/{loan_id}")
def delete_loan(loan_id: int, user: Dict[str, Any] = Depends(require_roles("admin"))):
    return op_delete_loan(loan_id, user["username"])


@router.get("/api/recycle")
def list_recycle(_: Dict[str, Any] = Depends(get_current_user)):
    from app.reports import _table_exists
    if not _table_exists("assets"):
        return {"items": [], "count": 0}
    rows = query_all("SELECT * FROM assets WHERE status='待回收' ORDER BY updated_at DESC, id DESC LIMIT 300")
    return {"items": rows, "count": len(rows)}


@router.post("/api/recycle/{asset_id}/recover")
def recover_recycle(asset_id: int, user: Dict[str, Any] = Depends(require_roles("admin", "operator"))):
    return op_recover_asset(asset_id, user["username"])


@router.post("/api/recycle/{asset_id}/scrap")
def scrap_recycle(asset_id: int, user: Dict[str, Any] = Depends(require_roles("admin"))):
    return op_scrap_asset(asset_id, user["username"])
