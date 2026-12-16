"""services/invoice_number_service.py::sync_sequence_from_manual_number, and
the uniqueness guard around the Admin-only manual invoice-number override in
routers/invoice.py::patch_invoice — see the comments on both for why: the
override bypasses atomic_generate_number_for_client entirely, so without this
the per-client counter never learns about a manually-set number, and the next
auto-generated invoice for that client eventually collides with it.
"""
from datetime import date

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from config.database import Base
import models  # noqa: F401 - registers every model on Base.metadata
from models.clients import Client
from models.employees import Employee
from models.invoice import Invoice
from models.projects import Project
from models.user_roles import UserRole
from routers.invoice import patch_invoice
from schemas.invoice import InvoicePatch
from services.invoice_number_service import atomic_generate_number_for_client, sync_sequence_from_manual_number


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    session.add(Employee(id="admin", user_id="admin", name="Jane Admin", email="jane@x.com"))
    session.add(Client(id="cli", name="Amerifence", client_number="80069"))
    session.flush()
    session.add(UserRole(id="role1", user_id="admin", role="admin"))
    session.add(Project(id="prj", client_id="cli", name="Fence Job", owner_id="admin"))
    session.add_all([
        Invoice(id="inv1", project_id="prj", status="draft", invoice_number="80069-003"),
        Invoice(id="inv2", project_id="prj", status="draft", invoice_number="80069-004"),
    ])
    session.commit()
    yield session
    session.close()


def _seq(db, client_id="cli"):
    return db.execute(text("SELECT last_sequence FROM client_invoice_sequences WHERE client_id=:cid"), {"cid": client_id}).scalar()


def test_sync_bumps_the_counter_up_to_a_higher_manual_number(db):
    assert _seq(db) is None
    sync_sequence_from_manual_number(db, "cli", "80069", "80069-004")
    assert _seq(db) == 4
    # Next auto-generated number continues past it instead of colliding.
    assert atomic_generate_number_for_client(db, "cli", "80069") == "80069-005"


def test_sync_never_moves_the_counter_down(db):
    sync_sequence_from_manual_number(db, "cli", "80069", "80069-010")
    sync_sequence_from_manual_number(db, "cli", "80069", "80069-002")  # a lower manual renumber later
    assert _seq(db) == 10


def test_sync_ignores_a_number_that_does_not_match_the_client(db):
    sync_sequence_from_manual_number(db, "cli", "80069", "SPECIAL-INVOICE-1")
    assert _seq(db) is None


def test_sync_recognizes_the_pegasus_prefix_too(db):
    sync_sequence_from_manual_number(db, "cli", "80069", "P80069-007")
    assert _seq(db) == 7


def test_reproduces_the_production_bug_then_shows_the_fix(db):
    """Exactly what happened in prod: an admin manually set 80069-004 while
    the counter was still at 3 (left over from whenever it was last bumped).
    Without a sync, the client's next invoice always collides."""
    db.execute(text(
        "INSERT INTO client_invoice_sequences (id, client_id, last_sequence) VALUES ('seq1', 'cli', 3)"
    ))
    db.commit()
    with pytest.raises(Exception):  # UniqueViolation on invoice_number
        num = atomic_generate_number_for_client(db, "cli", "80069")
        db.add(Invoice(id="inv3", project_id="prj", status="draft", invoice_number=num))
        db.commit()
    db.rollback()

    # The fix: syncing after the manual override (as patch_invoice now does)
    # leaves the counter past every manually-set number, so this never happens again.
    sync_sequence_from_manual_number(db, "cli", "80069", "80069-004")
    num = atomic_generate_number_for_client(db, "cli", "80069")
    assert num == "80069-005"
    db.add(Invoice(id="inv3", project_id="prj", status="draft", invoice_number=num))
    db.commit()  # does not raise


def test_patch_rejects_a_manual_number_already_used_by_another_invoice(db):
    with pytest.raises(HTTPException) as exc:
        patch_invoice("inv1", InvoicePatch(invoice_number="80069-004"), db=db, current_employee=db.get(Employee, "admin"))
    assert exc.value.status_code == 400
    assert "already in use" in exc.value.detail


def test_patch_accepts_a_fresh_manual_number_and_syncs_the_counter(db):
    out = patch_invoice("inv1", InvoicePatch(invoice_number="80069-010"), db=db, current_employee=db.get(Employee, "admin"))
    assert out.invoice_number == "80069-010"
    assert _seq(db) == 10
