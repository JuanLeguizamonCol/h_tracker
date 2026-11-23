from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from config.database import get_db
from utils.roles import require_admin
from schemas.project_hours_migration import MigrateHoursRequest, MigrationPlanOut, ProjectRosterMemberOut
from services.project_hours_migration import preview_migration, apply_migration, project_roster

project_hours_migration_router = APIRouter(prefix="/project-hours-migration", tags=["project-hours-migration"])


@project_hours_migration_router.get("/roster", response_model=List[ProjectRosterMemberOut], dependencies=[Depends(require_admin)])
def roster(project_id: str, db: Session = Depends(get_db)):
    """Who to pick from when migrating hours OFF this project — anyone with
    logged hours and/or a Staffing assignment on it, not just the formally
    assigned ones (someone logging against the wrong project may never have
    had a Staffing row there at all)."""
    return project_roster(db, project_id)


@project_hours_migration_router.post("/preview", response_model=MigrationPlanOut, dependencies=[Depends(require_admin)])
def preview(body: MigrateHoursRequest, db: Session = Depends(get_db)):
    """Same plan apply() would commit, rolled back instead — lets the panel
    show exactly what will happen before the admin confirms."""
    try:
        return preview_migration(db, body.source_project_id, body.target_project_id, body.user_ids)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@project_hours_migration_router.post("/apply", response_model=MigrationPlanOut, dependencies=[Depends(require_admin)])
def apply(body: MigrateHoursRequest, db: Session = Depends(get_db)):
    try:
        return apply_migration(db, body.source_project_id, body.target_project_id, body.user_ids)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
