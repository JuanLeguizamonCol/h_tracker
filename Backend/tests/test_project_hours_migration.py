"""Moving a specific employee's hours (and Staffing assignment) from one
project to another — services/project_hours_migration.py. Mirrors the rules
in jobs/consolidate_projects.py, just scoped to selected employees instead of
an entire project.
"""
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from config.database import Base
import models  # noqa: F401 - registers every model on Base.metadata
from models.clients import Client
from models.employees import Employee
from models.employee_projects import EmployeeProject
from models.invoice import Invoice
from models.invoice_lines import InvoiceLine
from models.invoice_time_entries import InvoiceTimeEntry
from models.projects import Project
from models.project_roles import ProjectRole
from models.time_entries import TimeEntry
from services.project_hours_migration import preview_migration, apply_migration, project_roster


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    session.add_all([
        Employee(id="emp1", user_id="emp1", name="Alex Worker", email="alex@x.com"),
        Employee(id="emp2", user_id="emp2", name="Sam Other", email="sam@x.com"),
        Client(id="cli", name="Acme"),
    ])
    session.flush()
    session.add_all([
        Project(id="wrong", client_id="cli", name="Wrong Project"),
        Project(id="right", client_id="cli", name="Right Project"),
    ])
    session.flush()
    session.add(ProjectRole(id="role_wrong", project_id="wrong", name="Developer", hourly_rate_usd=100))
    session.add(EmployeeProject(id="ep1", user_id="emp1", project_id="wrong", role_id="role_wrong", allocation_percentage=50))
    session.add_all([
        TimeEntry(id="t1", user_id="emp1", project_id="wrong", role_id="role_wrong", date=date(2026, 1, 5), hours=10, billable=True),
        TimeEntry(id="t2", user_id="emp1", project_id="wrong", role_id="role_wrong", date=date(2026, 1, 12), hours=8, billable=True),
        TimeEntry(id="t_other", user_id="emp2", project_id="wrong", date=date(2026, 1, 5), hours=5, billable=True),
    ])
    session.commit()
    yield session
    session.close()


def test_roster_includes_logged_hours_and_assignment_flag(db):
    rows = {r["user_id"]: r for r in project_roster(db, "wrong")}
    assert rows["emp1"]["logged_hours"] == 18.0 and rows["emp1"]["is_assigned"] is True
    assert rows["emp2"]["logged_hours"] == 5.0 and rows["emp2"]["is_assigned"] is False


def test_preview_does_not_commit_anything(db):
    plan = preview_migration(db, "wrong", "right", ["emp1"])
    assert plan.employees[0].entries_moved == 2
    assert plan.roles_created == ["Developer"]
    # Rolled back — nothing actually moved.
    assert db.query(TimeEntry).filter(TimeEntry.project_id == "wrong", TimeEntry.user_id == "emp1").count() == 2
    assert db.query(TimeEntry).filter(TimeEntry.project_id == "right").count() == 0


def test_apply_moves_only_the_selected_employee(db):
    plan = apply_migration(db, "wrong", "right", ["emp1"])
    emp_plan = plan.employees[0]
    assert emp_plan.user_id == "emp1"
    assert emp_plan.entries_moved == 2
    assert emp_plan.assignment_copied is True
    assert plan.roles_created == ["Developer"]

    moved = db.query(TimeEntry).filter(TimeEntry.project_id == "right", TimeEntry.user_id == "emp1").all()
    assert len(moved) == 2
    new_role = db.query(ProjectRole).filter(ProjectRole.project_id == "right").first()
    assert new_role is not None and new_role.name == "Developer"
    assert all(te.role_id == new_role.id for te in moved)

    assignment = db.query(EmployeeProject).filter(EmployeeProject.project_id == "right", EmployeeProject.user_id == "emp1").first()
    assert assignment is not None and assignment.allocation_percentage == 50

    # emp2 was never selected — their entry and the source project are untouched.
    assert db.query(TimeEntry).filter(TimeEntry.project_id == "wrong", TimeEntry.user_id == "emp2").count() == 1
    assert db.query(Project).filter(Project.id == "wrong").first().is_active is True


def test_reuses_an_existing_same_name_role_on_target(db):
    db.add(ProjectRole(id="role_right", project_id="right", name="developer", hourly_rate_usd=120))  # different case, same name
    db.commit()
    plan = apply_migration(db, "wrong", "right", ["emp1"])
    assert plan.roles_created == []
    assert plan.roles_reused == ["Developer"]
    moved = db.query(TimeEntry).filter(TimeEntry.project_id == "right", TimeEntry.user_id == "emp1").first()
    assert moved.role_id == "role_right"


def test_skips_assignment_already_staffed_on_target(db):
    db.add(EmployeeProject(id="ep_right", user_id="emp1", project_id="right", allocation_percentage=80))
    db.commit()
    plan = apply_migration(db, "wrong", "right", ["emp1"])
    emp_plan = plan.employees[0]
    assert emp_plan.assignment_copied is False
    assert emp_plan.assignment_skipped_reason == "already staffed on target"
    # The existing target assignment is untouched (not overwritten with 50%).
    assignment = db.query(EmployeeProject).filter(EmployeeProject.id == "ep_right").first()
    assert assignment.allocation_percentage == 80


def test_duplicate_same_day_entry_keeps_highest_hours(db):
    db.add(TimeEntry(id="t_existing", user_id="emp1", project_id="right", date=date(2026, 1, 5), hours=3, billable=True))
    db.commit()
    plan = apply_migration(db, "wrong", "right", ["emp1"])
    emp_plan = plan.employees[0]
    assert emp_plan.entries_discarded == 1
    remaining = db.query(TimeEntry).filter(
        TimeEntry.project_id == "right", TimeEntry.user_id == "emp1", TimeEntry.date == date(2026, 1, 5),
    ).all()
    assert len(remaining) == 1 and float(remaining[0].hours) == 10.0  # the moved 10h beat the existing 3h


def test_an_invoice_linked_duplicate_is_never_discarded(db):
    # The existing (lower-hours) entry on target is already invoiced, so it
    # must be the one that survives — even though the incoming (moved) entry
    # has more hours and would normally win on the hours rule alone.
    db.add(TimeEntry(id="t_existing", user_id="emp1", project_id="right", date=date(2026, 1, 5), hours=3, billable=True))
    db.add(Invoice(id="inv1", project_id="right", status="draft"))
    db.add(InvoiceLine(id="line1", invoice_id="inv1", user_id="emp1", employee_name="Alex Worker", hours=3, rate_snapshot=100, amount=300))
    db.add(InvoiceTimeEntry(id="link1", invoice_id="inv1", time_entry_id="t_existing"))
    db.commit()

    plan = apply_migration(db, "wrong", "right", ["emp1"])
    emp_plan = plan.employees[0]
    assert emp_plan.entries_discarded == 1  # the incoming 10h entry is the one that gets discarded
    assert len(plan.warnings) == 1
    assert "linked to an invoice" in plan.warnings[0]

    remaining = db.query(TimeEntry).filter(
        TimeEntry.project_id == "right", TimeEntry.user_id == "emp1", TimeEntry.date == date(2026, 1, 5),
    ).all()
    assert len(remaining) == 1 and float(remaining[0].hours) == 3.0
    assert remaining[0].id == "t_existing"


def test_two_invoiced_duplicates_both_survive(db):
    # Two invoice-linked rows in the same group: the hours rule can't
    # arbitrate between them, so both are kept rather than guessing which to drop.
    db.add_all([
        TimeEntry(id="t_existing1", user_id="emp1", project_id="right", date=date(2026, 1, 5), hours=3, billable=True),
        TimeEntry(id="t_existing2", user_id="emp1", project_id="right", date=date(2026, 1, 5), hours=4, billable=True),
    ])
    db.add(Invoice(id="inv1", project_id="right", status="draft"))
    db.add(InvoiceLine(id="line1", invoice_id="inv1", user_id="emp1", employee_name="Alex Worker", hours=3, rate_snapshot=100, amount=300))
    db.add_all([
        InvoiceTimeEntry(id="link1", invoice_id="inv1", time_entry_id="t_existing1"),
        InvoiceTimeEntry(id="link2", invoice_id="inv1", time_entry_id="t_existing2"),
    ])
    db.commit()

    plan = apply_migration(db, "wrong", "right", ["emp1"])
    emp_plan = plan.employees[0]
    assert emp_plan.invoice_protected_duplicates == 1  # one extra invoiced row kept alongside the chosen "keep"

    remaining = db.query(TimeEntry).filter(
        TimeEntry.project_id == "right", TimeEntry.user_id == "emp1", TimeEntry.date == date(2026, 1, 5),
    ).all()
    # The incoming 10h (non-invoiced) entry is discarded; both invoiced rows survive.
    assert {float(r.hours) for r in remaining} == {3.0, 4.0}


def test_rejects_same_source_and_target(db):
    with pytest.raises(ValueError):
        apply_migration(db, "wrong", "wrong", ["emp1"])


def test_rejects_empty_employee_list(db):
    with pytest.raises(ValueError):
        apply_migration(db, "wrong", "right", [])


def test_rejects_unknown_project(db):
    with pytest.raises(ValueError):
        apply_migration(db, "nope", "right", ["emp1"])
