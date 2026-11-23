from typing import List, Optional
from pydantic import BaseModel


class ProjectRosterMemberOut(BaseModel):
    user_id: str
    name: str
    logged_hours: float
    is_assigned: bool


class MigrateHoursRequest(BaseModel):
    source_project_id: str
    target_project_id: str
    user_ids: List[str]


class MigratedEmployeeOut(BaseModel):
    user_id: str
    name: str
    entries_moved: int
    entries_discarded: int
    invoice_protected_duplicates: int
    assignment_copied: bool
    assignment_skipped_reason: Optional[str] = None


class MigrationPlanOut(BaseModel):
    source_project_id: str
    source_project_name: str
    target_project_id: str
    target_project_name: str
    roles_created: List[str]
    roles_reused: List[str]
    employees: List[MigratedEmployeeOut]
    warnings: List[str]
