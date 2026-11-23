"""Move one or more employees' logged hours (and their Staffing assignment)
from a project they were wrongly staffed/logging on ("source") over to the
correct one ("target") — e.g. after creating a project that should have
existed from the start. Employee-scoped sibling of jobs/consolidate_projects.py
(which moves an ENTIRE project); this only ever touches the selected
employees, everyone else on the source project is left untouched.

Reuses the exact same safety rules as consolidate_projects.py:
  - Project roles: a source role is matched to a target role by name
    (case/whitespace-insensitive); reused if the target already has one,
    otherwise copied into the target project.
  - Staffing: if the employee is already assigned to the target project (any
    role), their source assignment is left alone; otherwise it's copied over,
    with its role remapped.
  - Time entries: project_id/role_id are repointed. If an employee ends up
    with more than one entry for the same (date, billable) in the target
    project, only the highest-hours one survives — unless a losing entry is
    already linked to an invoice (InvoiceTimeEntry), in which case it's kept
    untouched and flagged instead of silently discarding billed history.

Nothing on the source project is deleted or deactivated here (unlike the
whole-project script) — only these employees' own rows move; the source
project keeps whatever other people/history it still has.

`preview()` and `apply()` share the same planning logic (`_plan`) so what you
see before committing is exactly what happens — `apply()` just does the
planning inside the same transaction it commits, instead of rolling back.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from models.projects import Project
from models.project_roles import ProjectRole
from models.employee_projects import EmployeeProject
from models.time_entries import TimeEntry
from models.invoice_time_entries import InvoiceTimeEntry
from models.employees import Employee


def _norm(name: str) -> str:
    return " ".join((name or "").split()).strip().lower()


@dataclass
class EmployeePlan:
    user_id: str
    name: str
    entries_moved: int = 0
    entries_discarded: int = 0
    invoice_protected_duplicates: int = 0
    assignment_copied: bool = False
    assignment_skipped_reason: Optional[str] = None  # "already staffed on target" | None


@dataclass
class MigrationPlan:
    source_project_id: str
    source_project_name: str
    target_project_id: str
    target_project_name: str
    roles_created: List[str] = field(default_factory=list)
    roles_reused: List[str] = field(default_factory=list)
    employees: List[EmployeePlan] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


def _plan_roles(db: Session, source: Project, target: Project, source_role_ids: set) -> tuple[dict, list, list]:
    """Role id map covering only the roles these specific employees actually
    use on the source project — scoped narrower than the whole-project script
    since unrelated roles shouldn't be touched by a single employee's move."""
    if not source_role_ids:
        return {}, [], []
    target_roles_by_name = {_norm(r.name): r for r in db.query(ProjectRole).filter(ProjectRole.project_id == target.id).all()}
    source_roles = db.query(ProjectRole).filter(ProjectRole.id.in_(source_role_ids)).all()

    role_id_map: Dict[str, str] = {}
    to_create, to_reuse = [], []
    for role in source_roles:
        existing = target_roles_by_name.get(_norm(role.name))
        if existing:
            role_id_map[role.id] = existing.id
            to_reuse.append(role.name)
        else:
            to_create.append(role)
    return role_id_map, to_create, to_reuse


def _apply_roles(db: Session, target: Project, to_create: list) -> dict:
    created_map = {}
    for role in to_create:
        new_role = ProjectRole(
            project_id=target.id,
            name=role.name,
            hourly_rate_usd=role.hourly_rate_usd,
            min_hours_enabled=role.min_hours_enabled,
            min_hours=role.min_hours,
            min_hours_basis=role.min_hours_basis,
            additional_hours_enabled=role.additional_hours_enabled,
            additional_hours_rate=role.additional_hours_rate,
            fixed_fee_period=role.fixed_fee_period,
            fixed_fee_amount=role.fixed_fee_amount,
        )
        db.add(new_role)
        db.flush()
        created_map[role.id] = new_role.id
    return created_map


def _migrate(db: Session, source_project_id: str, target_project_id: str, user_ids: List[str]) -> MigrationPlan:
    source = db.query(Project).filter(Project.id == source_project_id).first()
    target = db.query(Project).filter(Project.id == target_project_id).first()
    if not source:
        raise ValueError("Source project not found.")
    if not target:
        raise ValueError("Target project not found.")
    if source.id == target.id:
        raise ValueError("Source and target must be different projects.")
    if not user_ids:
        raise ValueError("Select at least one employee to migrate.")

    names = dict(db.query(Employee.id, Employee.name).filter(Employee.id.in_(user_ids)).all())
    plan = MigrationPlan(
        source_project_id=source.id, source_project_name=source.name,
        target_project_id=target.id, target_project_name=target.name,
    )

    source_assignments = {
        a.user_id: a for a in db.query(EmployeeProject)
        .filter(EmployeeProject.project_id == source.id, EmployeeProject.user_id.in_(user_ids)).all()
    }
    source_entries_by_user: Dict[str, list] = defaultdict(list)
    for te in db.query(TimeEntry).filter(TimeEntry.project_id == source.id, TimeEntry.user_id.in_(user_ids)).all():
        source_entries_by_user[te.user_id].append(te)

    source_role_ids = {a.role_id for a in source_assignments.values() if a.role_id}
    for entries in source_entries_by_user.values():
        source_role_ids |= {te.role_id for te in entries if te.role_id}
    role_id_map, roles_to_create, roles_to_reuse = _plan_roles(db, source, target, source_role_ids)
    plan.roles_reused = roles_to_reuse
    created_role_map = _apply_roles(db, target, roles_to_create)
    role_id_map.update(created_role_map)
    plan.roles_created = [r.name for r in roles_to_create]

    target_user_ids_assigned = {
        row[0] for row in db.query(EmployeeProject.user_id).filter(EmployeeProject.project_id == target.id).all()
    }

    for user_id in user_ids:
        ep = EmployeePlan(user_id=user_id, name=names.get(user_id, user_id))

        assignment = source_assignments.get(user_id)
        if assignment:
            if user_id in target_user_ids_assigned:
                ep.assignment_skipped_reason = "already staffed on target"
            else:
                db.add(EmployeeProject(
                    user_id=user_id, project_id=target.id,
                    role_id=role_id_map.get(assignment.role_id, assignment.role_id) if assignment.role_id else None,
                    allocation_percentage=assignment.allocation_percentage,
                    start_date=assignment.start_date, end_date=assignment.end_date,
                    assigned_by=assignment.assigned_by,
                ))
                ep.assignment_copied = True

        entries = source_entries_by_user.get(user_id, [])
        for te in entries:
            te.project_id = target.id
            if te.role_id:
                te.role_id = role_id_map.get(te.role_id, te.role_id)
        ep.entries_moved = len(entries)
        plan.employees.append(ep)
    db.flush()

    # Duplicate resolution — scoped to just the migrated employees, grouping
    # ALL of their entries now in target (pre-existing + just-moved) by
    # (date, billable). Mirrors jobs/consolidate_projects.py exactly.
    invoiced_entry_ids = {
        row[0] for row in db.query(InvoiceTimeEntry.time_entry_id)
        .join(TimeEntry, TimeEntry.id == InvoiceTimeEntry.time_entry_id)
        .filter(TimeEntry.project_id == target.id, TimeEntry.user_id.in_(user_ids)).all()
    }
    all_target_entries = db.query(TimeEntry).filter(TimeEntry.project_id == target.id, TimeEntry.user_id.in_(user_ids)).all()
    groups: Dict[tuple, list] = defaultdict(list)
    for te in all_target_entries:
        groups[(te.user_id, te.date, te.billable)].append(te)

    ep_by_user = {ep.user_id: ep for ep in plan.employees}
    for (user_id, _date, _billable), rows in groups.items():
        if len(rows) <= 1:
            continue
        protected = [r for r in rows if r.id in invoiced_entry_ids]
        candidates = protected if protected else rows
        naive_keep = max(rows, key=lambda r: (Decimal(r.hours), r.created_at))
        keep = max(candidates, key=lambda r: (Decimal(r.hours), r.created_at))
        to_delete = [r for r in rows if r.id != keep.id and r.id not in invoiced_entry_ids]
        kept_protected = [r for r in rows if r.id != keep.id and r.id in invoiced_entry_ids]
        for r in to_delete:
            db.delete(r)
        ep = ep_by_user.get(user_id)
        if ep:
            ep.entries_discarded += len(to_delete)
            ep.invoice_protected_duplicates += len(kept_protected)
        if keep.id != naive_keep.id:
            plan.warnings.append(
                f"{names.get(user_id, user_id)} — {_date}: kept the {keep.hours}h entry linked to an invoice "
                f"instead of the higher-hours one, to avoid disturbing billed history."
            )

    db.flush()
    return plan


def project_roster(db: Session, project_id: str) -> List[dict]:
    """Everyone with logged hours and/or a Staffing assignment on this
    project — the source-side picker for which specific people to migrate
    (deliberately not just the formally-assigned roster: someone logging
    hours against the wrong project may never have had a Staffing row there
    at all, which is exactly the mistake this tool exists to fix)."""
    hours_by_user = dict(
        db.query(TimeEntry.user_id, func.sum(TimeEntry.hours))
        .filter(TimeEntry.project_id == project_id)
        .group_by(TimeEntry.user_id).all()
    )
    assigned_user_ids = {
        row[0] for row in db.query(EmployeeProject.user_id).filter(EmployeeProject.project_id == project_id).all()
    }
    user_ids = set(hours_by_user) | assigned_user_ids
    if not user_ids:
        return []
    names = dict(db.query(Employee.id, Employee.name).filter(Employee.id.in_(user_ids)).all())
    rows = [
        {
            "user_id": uid,
            "name": names.get(uid, uid),
            "logged_hours": float(hours_by_user.get(uid, 0) or 0),
            "is_assigned": uid in assigned_user_ids,
        }
        for uid in user_ids
    ]
    rows.sort(key=lambda r: r["name"].lower())
    return rows


def preview_migration(db: Session, source_project_id: str, target_project_id: str, user_ids: List[str]) -> MigrationPlan:
    """Same transaction as apply_migration, rolled back instead of committed —
    so what's shown is exactly what would happen."""
    plan = _migrate(db, source_project_id, target_project_id, user_ids)
    db.rollback()
    return plan


def apply_migration(db: Session, source_project_id: str, target_project_id: str, user_ids: List[str]) -> MigrationPlan:
    plan = _migrate(db, source_project_id, target_project_id, user_ids)
    db.commit()
    return plan
