from typing import List, Optional
from datetime import datetime, date
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response
from sqlalchemy.orm import Session
from sqlalchemy import text as sql_text
from sqlalchemy.exc import IntegrityError

from config.database import get_db
from utils.auth_jwt import get_current_employee
from utils.section_access import require_section_edit
from utils.roles import get_role, is_super_admin
from services.invoice import create_invoice, get_invoices, get_invoice, update_invoice, delete_invoice
from services.invoice_number_service import sync_sequence_from_manual_number
from services.invoice_expenses import create_expense, get_expenses, get_expense, update_expense, delete_expense
from services.export_pdf import generate_invoice_pdf
from services.export_excel import generate_invoice_xlsx, generate_invoices_report_xlsx
from schemas.invoice import (
    InvoiceCreate, InvoiceUpdate, InvoiceOut,
    InvoiceEditDataOut, InvoiceEditClient, InvoiceEditProject, InvoiceEditLine, InvoiceEditExpense,
    InvoiceEditTimeDetail, InvoiceManagedServices,
    InvoicePatch, ManagedServicesMinimumsUpdate, FixedFeePreviewOut, AddEmployeeToInvoiceBody,
)
from schemas.projects import FixedFeePeriod
from services.fixed_fee_calc import compute_fixed_fee
from schemas.invoice_expenses import InvoiceExpenseCreate
from schemas.invoice_lines import InvoiceLineUpdate
from models.invoice import Invoice
from models.invoice_lines import InvoiceLine
from models.invoice_expenses import InvoiceExpense
from models.time_entries import TimeEntry
from models.projects import Project
from models.project_roles import ProjectRole
from models.clients import Client
from models.employees import Employee
from models.user_roles import UserRole
from models.invoice_time_entries import InvoiceTimeEntry
from models.employee_projects import EmployeeProject
from services.invoice_hours_on_hold import upsert_on_hold_entry, delete_on_hold_entry
from services.invoice_time_detail import build_time_detail, week_start
from models.invoice_line_weeks import InvoiceLineWeek
from services.managed_services_breakdown import build_managed_services_breakdown, role_entries_by_role
from models.invoice_role_minimums import InvoiceRoleMinimum
from models.invoice_fees import InvoiceFee
from sqlalchemy import func
import uuid

invoice_router = APIRouter(prefix="/invoices", tags=["invoices"])

# Exported files (PDF/XLSX) must always reflect the latest data/assets on
# disk — without this, browsers can silently reuse a stale cached response
# for the same URL (e.g. after fixing the invoice logo or editing a field),
# making a real fix look like it "didn't work".
_NO_CACHE_HEADERS = {"Cache-Control": "no-store, no-cache, must-revalidate", "Pragma": "no-cache"}


def _ensure_can_invoice_project(project: Project, employee: Employee, db: Session) -> None:
    """Only the project's owner may invoice it. Legacy projects without an owner
    fall back to admin-only so they stay invoiceable. Super admins (Jose
    Fornell, Gail Fornell, Juan Leguizamon) bypass this — they manage every
    project's invoices."""
    if is_super_admin(employee):
        return
    if project.owner_id:
        if project.owner_id != employee.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the project owner can invoice this project.",
            )
    elif get_role(db, employee.id) != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the project owner (an Admin) can invoice this project.",
        )


def _visible_project_ids(employee: Employee, db: Session) -> Optional[set]:
    """None = unrestricted (super admin, sees every invoice). Otherwise the
    set of project ids this admin owns — everything else must be filtered
    out so a regular Admin isn't overloaded with, or able to touch, invoices
    for projects they don't own."""
    if is_super_admin(employee):
        return None
    return {
        row[0] for row in db.query(Project.id).filter(Project.owner_id == employee.id).all()
    }


def _ensure_can_access_invoice(invoice, employee: Employee, db: Session) -> None:
    if is_super_admin(employee):
        return
    project = db.query(Project).filter(Project.id == invoice.project_id).first()
    if not project or project.owner_id != employee.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only access invoices for projects you own.",
        )


@invoice_router.get("/signatories")
def list_signatories(company: Optional[str] = None):
    """Return signatories for a given company (IPC or PI). Defaults to IPC."""
    from services.invoice_config import COMPANY_SIGNATORIES
    key = company if company in COMPANY_SIGNATORIES else "IPC"
    return COMPANY_SIGNATORIES[key]


@invoice_router.get("/preview-number")
def preview_invoice_number(project_id: str, db: Session = Depends(get_db)):
    """Preview next invoice number for a project's client, without incrementing the counter."""
    from services.invoice_number_service import preview_next_number_for_client
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    client = db.query(Client).filter(Client.id == project.client_id).first()
    if not client or not client.client_number:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This client has no Client Number set. Add one in the client's record before generating invoices.",
        )
    return {
        "invoice_number": preview_next_number_for_client(
            db, client.id, client.client_number, project.owner_company
        ),
        "client_number": client.client_number,
        "client_name": client.name,
    }


@invoice_router.get("/fixed-fee-preview", response_model=FixedFeePreviewOut)
def preview_fixed_fee(
    period: FixedFeePeriod,
    unit_amount: float,
    period_start: Optional[date] = None,
    period_end: Optional[date] = None,
):
    """What a fixed fee comes to for the days selected — used live by New Invoice
    and by the editor's Recalculate. Declared before the /{invoice_id} routes."""
    if unit_amount < 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Fixed fee amount cannot be negative.")
    try:
        result = compute_fixed_fee(unit_amount, period, period_start, period_end)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"period": period, "unit_amount": unit_amount, **result}


@invoice_router.post("/", response_model=InvoiceOut, status_code=status.HTTP_201_CREATED,
                      dependencies=[Depends(require_section_edit('invoices'))])
def create_new_invoice(
    invoice_in: InvoiceCreate,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    project = db.query(Project).filter(Project.id == invoice_in.project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    _ensure_can_invoice_project(project, current_employee, db)
    if project.status == "on_hold":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This project is on hold — its hours won't be billed until it's reactivated.",
        )

    invoice = create_invoice(db, invoice_in)

    # Pull in any Weekly Log expenses for this project that haven't been
    # billed yet (scoped to the invoice's period, if it has one — otherwise
    # every unbilled expense for the project, same as unlinked time entries).
    from services.project_expenses import pull_unbilled_expenses_into_invoice
    pull_unbilled_expenses_into_invoice(db, invoice)
    db.commit()
    db.refresh(invoice)

    # Notify project manager
    project = db.query(Project).filter(Project.id == invoice.project_id).first()
    if project and project.manager_id:
        from services.notifications import notify_invoice_generated
        notify_invoice_generated(
            db,
            invoice_id=invoice.id,
            invoice_number=invoice.invoice_number or invoice.id[:8],
            project_name=project.name,
            manager_id=project.manager_id,
            total=float(invoice.total or 0),
        )
        db.commit()
        db.refresh(invoice)
    if project and project.owner_id:
        from services.invoice_owner_notifications import notify_invoice_owner
        owner_email = db.query(Employee.email).filter(Employee.id == project.owner_id).scalar()
        notify_invoice_owner(
            owner_email,
            project_name=project.name,
            invoice_id=invoice.id,
            invoice_number=invoice.invoice_number or invoice.id[:8],
            total=float(invoice.total or 0),
        )
    return invoice


@invoice_router.get("/", response_model=List[InvoiceOut])
def list_invoices(
    project_id: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    invoices = get_invoices(db, project_id=project_id, status=status)
    visible_ids = _visible_project_ids(current_employee, db)
    if visible_ids is not None:
        invoices = [inv for inv in invoices if inv.project_id in visible_ids]
    return invoices


@invoice_router.get("/check-hours")
def check_hours(
    project_id: str,
    period_start: Optional[str] = None,
    period_end: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Check if a project has unlinked billable time entries for the period."""
    linked_ids_result = db.execute(
        sql_text("SELECT time_entry_id FROM invoice_time_entries")
    ).fetchall()
    linked_ids = {row[0] for row in linked_ids_result}

    q = db.query(TimeEntry).filter(
        TimeEntry.project_id == project_id,
        TimeEntry.billable == True,
        TimeEntry.status == 'normal',
    )
    # Each bound applies independently — mirrors GET /time-entries's
    # date_gte/date_lte — so a caller who only sets one end of the range
    # (an open-ended period) gets a preview that matches what actually gets
    # linked at creation time, not a count that silently ignores it.
    if period_start:
        q = q.filter(TimeEntry.date >= datetime.strptime(period_start, "%Y-%m-%d").date())
    if period_end:
        q = q.filter(TimeEntry.date <= datetime.strptime(period_end, "%Y-%m-%d").date())
    entries = q.all()
    available = [e for e in entries if e.id not in linked_ids]

    total_hours = sum(float(e.hours) for e in available)
    return {
        "has_entries": len(available) > 0,
        "total_hours": total_hours,
        "total_amount": 0.0,
        "entry_count": len(available),
    }


def _build_edit_data(invoice_id: str, db: Session) -> dict:
    """Shared helper — returns a plain dict suitable for PDF/Excel generators and the API response."""
    invoice = get_invoice(db, invoice_id)
    project = db.query(Project).filter(Project.id == invoice.project_id).first()
    client = db.query(Client).filter(Client.id == project.client_id).first() if project else None

    signatory = (
        db.query(Employee).filter(Employee.id == invoice.signatory_employee_id).first()
        if invoice.signatory_employee_id else None
    )

    # Batch the per-line lookups to avoid N+1 queries (one role query + one
    # hours-aggregate query per line). Roles for all line employees in one go…
    line_user_ids = {ln.user_id for ln in invoice.lines if ln.user_id}
    role_by_user = dict(
        db.query(UserRole.user_id, UserRole.role).filter(UserRole.user_id.in_(line_user_ids)).all()
    ) if line_user_ids else {}
    # …and the original (linked) hours per employee for this invoice in one
    # grouped query instead of one aggregate per line.
    hours_by_user = dict(
        db.query(TimeEntry.user_id, func.coalesce(func.sum(TimeEntry.hours), 0))
        .join(InvoiceTimeEntry, InvoiceTimeEntry.time_entry_id == TimeEntry.id)
        .filter(InvoiceTimeEntry.invoice_id == invoice.id)
        .group_by(TimeEntry.user_id)
        .all()
    ) if line_user_ids else {}

    # Current rates for any ProjectRole a line was billed at — used to hint
    # in the panel when a line's rate can be pushed back onto the project.
    line_role_ids = {ln.role_id for ln in invoice.lines if ln.role_id}
    rate_by_role_id = dict(
        db.query(ProjectRole.id, ProjectRole.hourly_rate_usd).filter(ProjectRole.id.in_(line_role_ids)).all()
    ) if line_role_ids else {}

    lines_out = []
    for line in invoice.lines:
        # Preserve prior semantics: fall back to the line's own hours when there
        # are no linked entries (sum is 0/absent) or the line has no employee.
        original_hours = float(hours_by_user.get(line.user_id, 0) or line.hours)
        lines_out.append({
            "id": line.id,
            "user_id": line.user_id,
            "employee_name": line.employee_name,
            "title": line.role_name,
            "role": role_by_user.get(line.user_id),
            "role_id": line.role_id,
            "project_role_rate": float(rate_by_role_id[line.role_id]) if line.role_id in rate_by_role_id else None,
            "hours": float(line.hours),
            "hourly_rate": float(line.rate_snapshot),
            "discount_type": line.discount_type,
            "discount_value": float(line.discount_value) if line.discount_value is not None else 0.0,
            "amount": float(line.amount),
            "original_hours": original_hours,
            "fee_period": line.fee_period,
            "fee_unit_amount": float(line.fee_unit_amount) if line.fee_unit_amount is not None else None,
        })

    expenses_out = [
        {
            "id": exp.id,
            "date": exp.date,
            "professional": exp.professional,
            "vendor": exp.vendor,
            "description": exp.description,
            "category": exp.category,
            "amount_usd": float(exp.amount_usd),
            "payment_source": exp.payment_source,
            "receipt_attached": exp.receipt_attached,
            "notes": exp.notes,
        }
        for exp in get_expenses(db, invoice_id)
    ]

    linked_entries = db.query(TimeEntry.user_id, TimeEntry.date, TimeEntry.hours).join(
        InvoiceTimeEntry, InvoiceTimeEntry.time_entry_id == TimeEntry.id
    ).filter(InvoiceTimeEntry.invoice_id == invoice.id).all()

    # Lines already edited per-week (see patch_invoice's time_detail_weeks) —
    # those rows are that line's actual hours/discount, not just a display of
    # them, so both the Time Detail panel and the Managed Services minimum-
    # hours calc below use them instead of re-deriving a split.
    line_ids = [ln["id"] for ln in lines_out]
    saved_weeks_by_line: dict = {}
    if line_ids:
        for w in db.query(InvoiceLineWeek).filter(InvoiceLineWeek.invoice_line_id.in_(line_ids)).order_by(InvoiceLineWeek.week_start).all():
            saved_weeks_by_line.setdefault(w.invoice_line_id, []).append({
                "week_start": w.week_start, "hours": float(w.hours),
                "discount_type": w.discount_type, "discount_value": float(w.discount_value),
            })
    fallback_week = week_start(invoice.period_end or invoice.period_start or date.today())
    time_detail = build_time_detail(linked_entries, lines_out, saved_weeks_by_line, fallback_week)

    managed_services = None
    if project and project.is_managed_services:
        project_roles = db.query(ProjectRole).filter(ProjectRole.project_id == project.id).all()
        invoice_fees = db.query(InvoiceFee).filter(InvoiceFee.invoice_id == invoice.id).all()
        overrides = {
            o.role_id: o for o in
            db.query(InvoiceRoleMinimum).filter(InvoiceRoleMinimum.invoice_id == invoice.id).all()
        }
        managed_services = build_managed_services_breakdown(
            project_roles, lines_out, invoice_fees,
            role_entries_by_role(linked_entries, lines_out, saved_weeks_by_line),
            invoice.period_start, invoice.period_end, overrides,
        )

    return {
        "invoice": {
            "id": invoice.id,
            "project_id": invoice.project_id,
            "status": invoice.status,
            "subtotal": float(invoice.subtotal),
            "discount": float(invoice.discount),
            "total": float(invoice.total),
            "cap_amount": float(invoice.cap_amount) if invoice.cap_amount is not None else None,
            "fixed_fee_amount": float(invoice.fixed_fee_amount) if invoice.fixed_fee_amount is not None else None,
            "fixed_fee_period": invoice.fixed_fee_period,
            "fixed_fee_unit_amount": float(invoice.fixed_fee_unit_amount) if invoice.fixed_fee_unit_amount is not None else None,
            "managed_services_min_hours": float(invoice.managed_services_min_hours) if invoice.managed_services_min_hours is not None else None,
            "notes": invoice.notes,
            "invoice_number": invoice.invoice_number,
            "issue_date": invoice.issue_date,
            "due_date": invoice.due_date,
            "period_start": invoice.period_start,
            "period_end": invoice.period_end,
            "signatory_name": invoice.signatory_name,
            "signatory_title": invoice.signatory_title,
            "signatory_employee_id": invoice.signatory_employee_id,
            "signatory_signature_file_name": signatory.signature_file_name if signatory else None,
            "owner_company": invoice.owner_company or "IPC",
            "bill_to_contact": invoice.bill_to_contact,
            "bill_to_title": invoice.bill_to_title,
            "bill_to_company": invoice.bill_to_company,
            "bill_to_street_address_1": invoice.bill_to_street_address_1,
            "bill_to_street_address_2": invoice.bill_to_street_address_2,
            "bill_to_city": invoice.bill_to_city,
            "bill_to_state": invoice.bill_to_state,
            "bill_to_zip": invoice.bill_to_zip,
            "bank_name": invoice.bank_name,
            "bank_aba": invoice.bank_aba,
            "bank_account_name": invoice.bank_account_name,
            "bank_account_number": invoice.bank_account_number,
            "hide_discount_column": invoice.hide_discount_column,
            "hide_time_detail_page": invoice.hide_time_detail_page,
            "created_at": invoice.created_at,
            "updated_at": invoice.updated_at,
        },
        "client": {
            "id": client.id,
            "name": client.name,
            "email": client.email,
            "phone": client.phone,
            "manager_name": client.manager_name,
            "job_title": client.job_title,
            "street_address_1": client.street_address_1,
            "street_address_2": client.street_address_2,
            "city": client.city,
            "state": client.state,
            "zip": client.zip,
            "bank_name": client.bank_name,
            "bank_aba": client.bank_aba,
            "bank_account_name": client.bank_account_name,
            "bank_account_number": client.bank_account_number,
        } if client else None,
        "project": {
            "id": project.id, "name": project.name, "client_id": project.client_id,
            "owner_company": project.owner_company or "IPC",
            "is_fixed_fee": bool(project.is_fixed_fee),
            "is_managed_services": bool(project.is_managed_services),
            "managed_services_min_hours": float(project.managed_services_min_hours) if project.managed_services_min_hours is not None else None,
        } if project else None,
        "lines": lines_out,
        "expenses": expenses_out,
        "time_detail": time_detail,
        "managed_services": managed_services,
    }


@invoice_router.get("/export/report")
def export_invoices_report(
    status: Optional[str] = None,
    company: Optional[str] = None,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    """Export invoices (optionally filtered) as a multi-sheet XLSX report —
    scoped to the caller's own projects unless they're a super admin."""
    invoices = get_invoices(db, project_id=None, status=status)
    if company:
        invoices = [inv for inv in invoices if (inv.owner_company or "IPC") == company]
    visible_ids = _visible_project_ids(current_employee, db)
    if visible_ids is not None:
        invoices = [inv for inv in invoices if inv.project_id in visible_ids]
    invoices_data = [_build_edit_data(inv.id, db) for inv in invoices]
    xlsx_bytes = generate_invoices_report_xlsx(invoices_data)
    import datetime as dt
    filename = f"Invoices_Report_{dt.date.today()}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', **_NO_CACHE_HEADERS},
    )


@invoice_router.get("/{invoice_id}/edit-data", response_model=InvoiceEditDataOut)
def get_invoice_edit_data(
    invoice_id: str,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    invoice = get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    _ensure_can_access_invoice(invoice, current_employee, db)

    data = _build_edit_data(invoice_id, db)

    def _line(d):
        return InvoiceEditLine(**d)

    def _exp(d):
        return InvoiceEditExpense(**d)

    client_d = data["client"]
    project_d = data["project"]

    return InvoiceEditDataOut(
        invoice=invoice,
        client=InvoiceEditClient(**client_d) if client_d else None,
        project=InvoiceEditProject(**project_d) if project_d else None,
        lines=[_line(l) for l in data["lines"]],
        expenses=[_exp(e) for e in data["expenses"]],
        time_detail=[InvoiceEditTimeDetail(**d) for d in data["time_detail"]],
        managed_services=InvoiceManagedServices(**data["managed_services"]) if data["managed_services"] else None,
    )


def _managed_services_project_invoice(invoice_id: str, db: Session):
    invoice = get_invoice(db, invoice_id)
    project = db.query(Project).filter(Project.id == invoice.project_id).first()
    if not project or not project.is_managed_services:
        raise HTTPException(status_code=400, detail="Invoice is not for a Managed Services project")
    return invoice


def _recalculate_invoice_totals(invoice) -> None:
    """Subtotal/discount/total from `invoice.lines` — unless this invoice bills
    a single flat fee, in which case the fee amount IS the subtotal/total and
    hours-based line amounts (always 0 for fixed-fee lines) are ignored. Shared
    by patch_invoice and the plain-hourly recalculate endpoint below."""
    if invoice.fixed_fee_amount is not None:
        invoice.subtotal = float(invoice.fixed_fee_amount)
        invoice.discount = 0
        invoice.total = float(invoice.fixed_fee_amount)
    else:
        subtotal = sum(float(ln.amount) for ln in invoice.lines)
        total_discount = sum(
            (float(ln.amount) * float(ln.discount_value) / 100)
            if ln.discount_type == "percent"
            else float(ln.discount_value)
            for ln in invoice.lines
        )
        invoice.subtotal = subtotal
        invoice.discount = total_discount
        invoice.total = subtotal - total_discount


def _recalculate_managed_services_amount(invoice_id: str, db: Session) -> None:
    """Amount to Bill = every role's billed hours x rate (minimums applied per
    week/month/period) plus the additional-hours fees already on the invoice."""
    data = _build_edit_data(invoice_id, db)
    ms = data["managed_services"]
    fees_total = sum(f["total"] for f in ms["additional_fees"])
    total = round(ms["billed_total"] + fees_total, 2)
    invoice = get_invoice(db, invoice_id)
    invoice.fixed_fee_amount = total
    invoice.subtotal = total
    invoice.total = total
    db.commit()


@invoice_router.put("/{invoice_id}/managed-services/minimums", response_model=InvoiceEditDataOut,
                     dependencies=[Depends(require_section_edit('invoices'))])
def update_managed_services_minimums(
    invoice_id: str,
    payload: ManagedServicesMinimumsUpdate,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    """Edit this invoice's per-role minimum hours / basis and re-price the invoice."""
    invoice = _managed_services_project_invoice(invoice_id, db)
    _ensure_can_access_invoice(invoice, current_employee, db)
    valid_roles = {r.id for r in db.query(ProjectRole).filter(ProjectRole.project_id == invoice.project_id).all()}
    existing = {
        o.role_id: o for o in
        db.query(InvoiceRoleMinimum).filter(InvoiceRoleMinimum.invoice_id == invoice_id).all()
    }
    for item in payload.roles:
        if item.role_id not in valid_roles:
            raise HTTPException(status_code=400, detail="Role does not belong to this project")
        if item.min_hours is not None and item.min_hours < 0:
            raise HTTPException(status_code=400, detail="Minimum hours cannot be negative")
        row = existing.get(item.role_id)
        if row is None:
            db.add(InvoiceRoleMinimum(invoice_id=invoice_id, role_id=item.role_id,
                                      min_hours=item.min_hours, basis=item.basis))
        else:
            row.min_hours = item.min_hours
            row.basis = item.basis
    db.commit()
    _recalculate_managed_services_amount(invoice_id, db)
    return get_invoice_edit_data(invoice_id, db=db, current_employee=current_employee)


@invoice_router.post("/{invoice_id}/managed-services/recalculate", response_model=InvoiceEditDataOut,
                      dependencies=[Depends(require_section_edit('invoices'))])
def recalculate_managed_services(
    invoice_id: str,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    invoice = _managed_services_project_invoice(invoice_id, db)
    _ensure_can_access_invoice(invoice, current_employee, db)
    _recalculate_managed_services_amount(invoice_id, db)
    return get_invoice_edit_data(invoice_id, db=db, current_employee=current_employee)


@invoice_router.post("/{invoice_id}/recalculate", response_model=InvoiceEditDataOut,
                      dependencies=[Depends(require_section_edit('invoices'))])
def recalculate_invoice(
    invoice_id: str,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    """Pull current ProjectRole rates and linked TimeEntry hours into a draft
    invoice's lines — the ordinary-hourly-invoice equivalent of the Managed
    Services recalculate action above (that one re-derives a single fixed fee
    total; this one refreshes each line's rate/hours individually).

    Only refreshes TimeEntry rows already linked to this invoice via
    InvoiceTimeEntry — it does not discover and link brand-new unlinked
    entries for the period, to avoid any double-billing risk. A line that
    already has saved weekly detail (InvoiceLineWeek) keeps its hours as
    managed by the Time Detail panel; only its rate refreshes.
    """
    invoice = get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    _ensure_can_access_invoice(invoice, current_employee, db)
    if invoice.status != "draft":
        raise HTTPException(status_code=400, detail="Only draft invoices can be recalculated")
    if invoice.fixed_fee_amount is not None:
        raise HTTPException(
            status_code=400,
            detail="Fixed-fee invoices use the Managed Services recalculate action instead",
        )

    lines = db.query(InvoiceLine).filter(InvoiceLine.invoice_id == invoice_id).all()
    role_ids = {ln.role_id for ln in lines if ln.role_id}
    rate_by_role_id = dict(
        db.query(ProjectRole.id, ProjectRole.hourly_rate_usd).filter(ProjectRole.id.in_(role_ids)).all()
    ) if role_ids else {}

    hours_by_user = dict(
        db.query(TimeEntry.user_id, func.coalesce(func.sum(TimeEntry.hours), 0))
        .join(InvoiceTimeEntry, InvoiceTimeEntry.time_entry_id == TimeEntry.id)
        .filter(InvoiceTimeEntry.invoice_id == invoice_id)
        .group_by(TimeEntry.user_id)
        .all()
    )

    line_ids = [ln.id for ln in lines]
    lines_with_weeks = {
        row[0] for row in db.query(InvoiceLineWeek.invoice_line_id)
        .filter(InvoiceLineWeek.invoice_line_id.in_(line_ids)).distinct().all()
    } if line_ids else set()

    for line in lines:
        if line.fee_period:
            continue  # fixed-fee line within an otherwise-hourly invoice — amount IS the fee, not hours x rate
        if line.role_id and line.role_id in rate_by_role_id:
            line.rate_snapshot = rate_by_role_id[line.role_id]
        if line.id not in lines_with_weeks and line.user_id in hours_by_user:
            line.hours = hours_by_user[line.user_id]
        line.amount = float(line.hours) * float(line.rate_snapshot)

    db.flush()
    db.refresh(invoice)
    _recalculate_invoice_totals(invoice)
    db.commit()
    return get_invoice_edit_data(invoice_id, db=db, current_employee=current_employee)


@invoice_router.post("/{invoice_id}/add-employee", response_model=InvoiceEditDataOut,
                      dependencies=[Depends(require_section_edit('invoices'))])
def add_employee_to_invoice(
    invoice_id: str,
    body: AddEmployeeToInvoiceBody,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    """Add a line for an employee who was missed when this invoice was first
    built — e.g. they logged their hours late. Finds their unbilled (unlinked)
    TimeEntry rows for this invoice's project and period, links them, and
    either folds them into their existing line (if they're already on this
    invoice) or creates a new one. Works on an already-issued invoice, not
    just drafts — that's the whole point (no more delete-and-recreate).
    """
    invoice = get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    _ensure_can_access_invoice(invoice, current_employee, db)
    if invoice.status in ("paid", "cancelled", "voided"):
        raise HTTPException(status_code=400, detail=f"Cannot add hours to a {invoice.status} invoice")
    if invoice.fixed_fee_amount is not None:
        raise HTTPException(
            status_code=400,
            detail="This invoice bills a flat fee — add the employee from the project's roles/minimums instead",
        )

    employee = db.query(Employee).filter(Employee.id == body.user_id).first()
    if not employee:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")

    linked_ids = {
        row[0] for row in db.query(InvoiceTimeEntry.time_entry_id).all()
    }
    entries_q = db.query(TimeEntry).filter(
        TimeEntry.project_id == invoice.project_id,
        TimeEntry.user_id == body.user_id,
        TimeEntry.billable == True,  # noqa: E712
        TimeEntry.status == "normal",
    )
    if invoice.period_start:
        entries_q = entries_q.filter(TimeEntry.date >= invoice.period_start)
    if invoice.period_end:
        entries_q = entries_q.filter(TimeEntry.date <= invoice.period_end)
    available = [e for e in entries_q.all() if e.id not in linked_ids]

    if not available:
        raise HTTPException(
            status_code=400,
            detail="No unbilled hours found for this employee on this project in the invoice's period.",
        )

    hours = sum(float(e.hours) for e in available)

    assignment = db.query(EmployeeProject).filter(
        EmployeeProject.project_id == invoice.project_id,
        EmployeeProject.user_id == body.user_id,
    ).first()
    role = db.query(ProjectRole).filter(ProjectRole.id == assignment.role_id).first() if assignment and assignment.role_id else None
    rate = float(role.hourly_rate_usd) if role else 0.0

    existing_line = db.query(InvoiceLine).filter(
        InvoiceLine.invoice_id == invoice_id,
        InvoiceLine.user_id == body.user_id,
    ).first()
    if existing_line:
        existing_line.hours = float(existing_line.hours) + hours
        existing_line.amount = float(existing_line.hours) * float(existing_line.rate_snapshot)
    else:
        db.add(InvoiceLine(
            id=str(uuid.uuid4()),
            invoice_id=invoice_id,
            user_id=body.user_id,
            employee_name=employee.name,
            role_name=role.name if role else None,
            role_id=role.id if role else None,
            hours=hours,
            rate_snapshot=rate,
            amount=hours * rate,
        ))

    for entry in available:
        db.add(InvoiceTimeEntry(id=str(uuid.uuid4()), invoice_id=invoice_id, time_entry_id=entry.id))

    db.flush()
    db.refresh(invoice)
    _recalculate_invoice_totals(invoice)
    db.commit()
    return get_invoice_edit_data(invoice_id, db=db, current_employee=current_employee)


@invoice_router.delete("/{invoice_id}/lines/{line_id}", response_model=InvoiceEditDataOut,
                        dependencies=[Depends(require_section_edit('invoices'))])
def remove_invoice_line(
    invoice_id: str,
    line_id: str,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    """Removes one person's line from the invoice entirely — the inverse of
    add_employee_to_invoice above. Their hours stop being billed here and go
    back to being available for a future invoice (their TimeEntry rows are
    unlinked, not deleted)."""
    invoice = get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    _ensure_can_access_invoice(invoice, current_employee, db)
    if invoice.status in ("paid", "cancelled", "voided"):
        raise HTTPException(status_code=400, detail=f"Cannot edit a {invoice.status} invoice")

    line = db.query(InvoiceLine).filter(InvoiceLine.id == line_id, InvoiceLine.invoice_id == invoice_id).first()
    if not line:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice line not found")

    if line.user_id:
        their_entry_ids = {
            row[0] for row in db.query(TimeEntry.id).filter(TimeEntry.user_id == line.user_id).all()
        }
        if their_entry_ids:
            db.query(InvoiceTimeEntry).filter(
                InvoiceTimeEntry.invoice_id == invoice_id,
                InvoiceTimeEntry.time_entry_id.in_(their_entry_ids),
            ).delete(synchronize_session=False)

    # Explicit, rather than relying on the FK's ondelete=CASCADE — matches
    # the time_detail_weeks handling in patch_invoice below.
    db.query(InvoiceLineWeek).filter(InvoiceLineWeek.invoice_line_id == line_id).delete()
    db.delete(line)
    db.flush()
    db.refresh(invoice)
    _recalculate_invoice_totals(invoice)
    db.commit()
    return get_invoice_edit_data(invoice_id, db=db, current_employee=current_employee)


@invoice_router.patch("/{invoice_id}", response_model=InvoiceOut, dependencies=[Depends(require_section_edit('invoices'))])
def patch_invoice(
    invoice_id: str,
    patch_in: InvoicePatch,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    invoice = get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    _ensure_can_access_invoice(invoice, current_employee, db)

    # Manual invoice-number override — Admin only. A deliberate correction
    # (e.g. re-sequencing after a mistake), not part of the normal
    # auto-generated numbering flow, so it's gated tighter than the rest of
    # the panel (project owner).
    if patch_in.invoice_number is not None and patch_in.invoice_number != invoice.invoice_number:
        if get_role(db, current_employee.id) != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only Admin users can manually change an invoice number.",
            )
        new_number = patch_in.invoice_number.strip()
        if not new_number:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invoice number cannot be empty.")
        if db.query(Invoice.id).filter(Invoice.invoice_number == new_number, Invoice.id != invoice.id).first():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f'"{new_number}" is already in use by another invoice.')
        invoice.invoice_number = new_number
        # Keeps the client's auto-numbering counter in sync with this manual
        # override, so the NEXT auto-generated invoice for this client doesn't
        # collide with it later — see invoice_number_service.py.
        project = db.query(Project).filter(Project.id == invoice.project_id).first()
        client = db.query(Client).filter(Client.id == project.client_id).first() if project else None
        if client and client.client_number:
            sync_sequence_from_manual_number(db, client.id, client.client_number, new_number)

    # Update simple invoice fields
    # Note: owner_company no longer drives invoice numbering — the number is
    # locked to the client at creation time and only an Admin can change it
    # afterward (handled above).
    simple_fields = [
        "status", "cap_amount", "fixed_fee_amount", "issue_date", "due_date",
        "period_start", "period_end", "notes", "signatory_name", "signatory_title",
        "signatory_employee_id", "owner_company",
        "bill_to_contact", "bill_to_title", "bill_to_company",
        "bill_to_street_address_1", "bill_to_street_address_2",
        "bill_to_city", "bill_to_state", "bill_to_zip",
        "bank_name", "bank_aba", "bank_account_name", "bank_account_number",
        "hide_discount_column", "hide_time_detail_page",
    ]
    for field in simple_fields:
        value = getattr(patch_in, field)
        if value is not None:
            setattr(invoice, field, value)

    # Bill To and bank fields mirror Client's own columns 1:1 (see
    # models/invoice.py / models/clients.py) — editing one here always writes
    # through to the shared Client record too, so this panel and the Client
    # edit form never drift apart, and the next invoice for this client
    # already defaults to the corrected info instead of needing the same fix
    # again every time.
    _INVOICE_TO_CLIENT_SYNC_FIELD = {
        "bill_to_contact": "manager_name",
        "bill_to_title": "job_title",
        "bill_to_company": "name",
        "bill_to_street_address_1": "street_address_1",
        "bill_to_street_address_2": "street_address_2",
        "bill_to_city": "city",
        "bill_to_state": "state",
        "bill_to_zip": "zip",
        "bank_name": "bank_name",
        "bank_aba": "bank_aba",
        "bank_account_name": "bank_account_name",
        "bank_account_number": "bank_account_number",
    }
    if any(getattr(patch_in, f) is not None for f in _INVOICE_TO_CLIENT_SYNC_FIELD):
        project = db.query(Project).filter(Project.id == invoice.project_id).first()
        client = db.query(Client).filter(Client.id == project.client_id).first() if project else None
        if client:
            for invoice_field, client_field in _INVOICE_TO_CLIENT_SYNC_FIELD.items():
                value = getattr(patch_in, invoice_field)
                if value is not None:
                    setattr(client, client_field, value)

    # Update lines
    if patch_in.lines:
        for line_patch in patch_in.lines:
            line = db.query(InvoiceLine).filter(
                InvoiceLine.id == line_patch.id,
                InvoiceLine.invoice_id == invoice_id,
            ).first()
            if line and line.fee_period:
                # Fixed-fee line: its amount IS the fee (editable), not hours x
                # rate. Hours are reference only; a discount doesn't apply.
                if line_patch.hours is not None:
                    line.hours = line_patch.hours
                if line_patch.amount is not None:
                    if line_patch.amount < 0:
                        raise HTTPException(status_code=400, detail="A fixed fee cannot be negative")
                    line.amount = line_patch.amount
                line.discount_type = "amount"
                line.discount_value = 0
            elif line:
                if line_patch.role_id is not None and line_patch.role_id != line.role_id:
                    new_role = db.query(ProjectRole).filter(ProjectRole.id == line_patch.role_id).first()
                    if not new_role:
                        raise HTTPException(status_code=400, detail="Role not found")
                    line.role_id = new_role.id
                    line.role_name = new_role.name
                    # Rides along with the role unless this same patch also
                    # specifies an explicit rate (handled below).
                    if line_patch.rate_snapshot is None:
                        line.rate_snapshot = new_role.hourly_rate_usd
                if line_patch.hours is not None:
                    line.hours = line_patch.hours
                if line_patch.rate_snapshot is not None:
                    # If the project never had a rate for this line's role
                    # (role assigned but hourly_rate_usd left at 0), fixing it
                    # here also sets it on the project so future invoices for
                    # this role bill correctly without needing the same fix
                    # again.
                    if line.role_id and line_patch.rate_snapshot != float(line.rate_snapshot):
                        role = db.query(ProjectRole).filter(ProjectRole.id == line.role_id).first()
                        if role and float(role.hourly_rate_usd or 0) == 0:
                            role.hourly_rate_usd = line_patch.rate_snapshot
                    line.rate_snapshot = line_patch.rate_snapshot
                if line_patch.discount_type is not None:
                    line.discount_type = line_patch.discount_type
                if line_patch.discount_value is not None:
                    line.discount_value = line_patch.discount_value
                # Recompute amount
                line.amount = float(line.hours) * float(line.rate_snapshot)

    # Update time detail (weekly hours/discount edits) — once a line has any
    # saved weeks, they ARE its hours/discount from here on: the line's own
    # hours/discount_type/discount_value become just their sum, overriding
    # whatever the coarse `lines` patch above set for it. Runs after that
    # loop specifically so it wins for lines present in both.
    if patch_in.time_detail_weeks is not None:
        weeks_by_line: dict = {}
        for w in patch_in.time_detail_weeks:
            weeks_by_line.setdefault(w.line_id, []).append(w)
        lines_by_id = {ln.id: ln for ln in invoice.lines}
        for line_id, weeks in weeks_by_line.items():
            line = lines_by_id.get(line_id)
            if not line:
                raise HTTPException(status_code=400, detail="Line does not belong to this invoice")
            db.query(InvoiceLineWeek).filter(InvoiceLineWeek.invoice_line_id == line_id).delete()
            rate = float(line.rate_snapshot)
            total_hours = 0.0
            total_discount = 0.0
            for w in weeks:
                # A fixed-fee line bills its fee, so weekly hours are reference
                # only and never carry a discount.
                week_discount = 0 if line.fee_period else w.discount_value
                db.add(InvoiceLineWeek(
                    invoice_line_id=line_id, week_start=w.week_start,
                    hours=w.hours, discount_type=w.discount_type, discount_value=week_discount,
                ))
                total_hours += w.hours
                subtotal = w.hours * rate
                total_discount += (subtotal * week_discount / 100) if w.discount_type == "percent" else week_discount
            line.hours = total_hours
            if not line.fee_period:
                line.discount_type = "amount"
                line.discount_value = total_discount
                line.amount = total_hours * rate

    # Recompute invoice subtotal/total from lines — unless this invoice bills a
    # single flat fee, in which case the fee amount IS the subtotal/total and
    # hours-based line amounts (always 0 for fixed-fee lines) are ignored.
    db.flush()
    db.refresh(invoice)
    _recalculate_invoice_totals(invoice)

    # Handle expenses (upsert)
    if patch_in.expenses is not None:
        for exp_patch in patch_in.expenses:
            if exp_patch.id is None:
                # Create new expense
                new_exp = InvoiceExpense(
                    id=str(uuid.uuid4()),
                    invoice_id=invoice_id,
                    date=exp_patch.date,
                    professional=exp_patch.professional,
                    vendor=exp_patch.vendor,
                    description=exp_patch.description,
                    category=exp_patch.category or "Other",
                    amount_usd=exp_patch.amount_usd or 0,
                    payment_source=exp_patch.payment_source,
                    receipt_attached=exp_patch.receipt_attached or False,
                    notes=exp_patch.notes,
                )
                db.add(new_exp)
            else:
                exp = db.query(InvoiceExpense).filter(
                    InvoiceExpense.id == exp_patch.id,
                    InvoiceExpense.invoice_id == invoice_id,
                ).first()
                if exp:
                    for field in ["date", "professional", "vendor", "description", "category",
                                  "amount_usd", "payment_source", "receipt_attached", "notes"]:
                        value = getattr(exp_patch, field)
                        if value is not None:
                            setattr(exp, field, value)

    # Handle on-hold entries (upsert / delete per line)
    if patch_in.on_hold_entries:
        for entry in patch_in.on_hold_entries:
            if entry.has_on_hold and entry.original_hours > entry.billed_hours:
                upsert_on_hold_entry(
                    db,
                    invoice_id=invoice_id,
                    line_id=entry.line_id,
                    employee_name=entry.employee_name,
                    original_hours=entry.original_hours,
                    billed_hours=entry.billed_hours,
                    rate=entry.rate,
                    reason=entry.reason,
                )
            else:
                delete_on_hold_entry(db, invoice_id=invoice_id, line_id=entry.line_id)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That invoice number is already in use by another invoice.",
        )
    db.refresh(invoice)
    return invoice


@invoice_router.get("/{invoice_id}/export/pdf")
def export_invoice_pdf(
    invoice_id: str,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    invoice = get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    _ensure_can_access_invoice(invoice, current_employee, db)
    edit_data = _build_edit_data(invoice_id, db)
    pdf_bytes = generate_invoice_pdf(edit_data)
    inv_label = invoice.invoice_number or invoice_id[:8]
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="INV-{inv_label}.pdf"', **_NO_CACHE_HEADERS},
    )


@invoice_router.get("/{invoice_id}/export/xlsx")
def export_invoice_xlsx(
    invoice_id: str,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    invoice = get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    _ensure_can_access_invoice(invoice, current_employee, db)
    edit_data = _build_edit_data(invoice_id, db)
    xlsx_bytes = generate_invoice_xlsx(edit_data)
    inv_label = invoice.invoice_number or invoice_id[:8]
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="INV-{inv_label}.xlsx"', **_NO_CACHE_HEADERS},
    )


@invoice_router.get("/{invoice_id}", response_model=InvoiceOut)
def get_invoice_detail(
    invoice_id: str,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    invoice = get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    _ensure_can_access_invoice(invoice, current_employee, db)
    return invoice


@invoice_router.put("/{invoice_id}", response_model=InvoiceOut, dependencies=[Depends(require_section_edit('invoices'))])
def update_invoice_detail(
    invoice_id: str,
    invoice_in: InvoiceUpdate,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    invoice = get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    _ensure_can_access_invoice(invoice, current_employee, db)
    invoice = update_invoice(db, invoice_id, invoice_in)
    return invoice


@invoice_router.delete("/{invoice_id}", status_code=status.HTTP_204_NO_CONTENT,
                       dependencies=[Depends(require_section_edit('invoices'))])
def delete_invoice_detail(
    invoice_id: str,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(get_current_employee),
):
    invoice = get_invoice(db, invoice_id)
    if not invoice:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    _ensure_can_access_invoice(invoice, current_employee, db)
    try:
        deleted = delete_invoice(db, invoice_id)
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete this invoice because it has linked records.",
        )
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
