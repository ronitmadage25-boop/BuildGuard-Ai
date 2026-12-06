"""Project, wing, floor, and assignment management API endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.modules.identity.dependencies import (
    get_client_ip,
    get_current_active_user,
    get_user_agent,
    require_admin,
)
from app.modules.identity.models import User
from app.modules.inventory import repository, service
from app.modules.inventory.schemas import (
    FloorCreateRequest,
    FloorResponse,
    PaginatedProjectsResponse,
    ProjectAssignmentRequest,
    ProjectAssignmentResponse,
    ProjectCreateRequest,
    ProjectResponse,
    ProjectStatus,
    ProjectUpdateRequest,
    WingCreateRequest,
    WingResponse,
)

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = service.create_project(
        db,
        admin_user=admin_user,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return ProjectResponse.model_validate(project)


@router.get("", response_model=PaginatedProjectsResponse)
def list_projects(
    include_archived: bool = Query(default=False),
    assigned_only: bool = Query(default=False),
    status_filter: ProjectStatus | None = Query(default=None, alias="status"),
    project_type: str | None = Query(default=None),
    city: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> PaginatedProjectsResponse:
    items, total = repository.list_projects(
        db,
        company_id=current_user.company_id,
        is_admin=current_user.role.name == "ADMIN",
        user_id=current_user.id,
        include_archived=include_archived,
        assigned_only=assigned_only,
        status_filter=status_filter,
        project_type=project_type,
        city=city,
        search=search,
        page=page,
        page_size=page_size,
    )
    return PaginatedProjectsResponse(
        items=[ProjectResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = service.get_project_detail(
        db, current_user=current_user, project_id=project_id
    )
    return ProjectResponse.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectResponse)
def update_project(
    project_id: uuid.UUID,
    payload: ProjectUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = service.update_project(
        db,
        admin_user=admin_user,
        project_id=project_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return ProjectResponse.model_validate(project)


@router.post("/{project_id}/archive", response_model=ProjectResponse)
def archive_project(
    project_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    project = service.archive_project(
        db,
        admin_user=admin_user,
        project_id=project_id,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return ProjectResponse.model_validate(project)


@router.post(
    "/{project_id}/wings",
    response_model=WingResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_wing(
    project_id: uuid.UUID,
    payload: WingCreateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> WingResponse:
    wing = service.create_wing(
        db,
        admin_user=admin_user,
        project_id=project_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return WingResponse.model_validate(wing)


@router.get("/{project_id}/wings", response_model=list[WingResponse])
def list_wings(
    project_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[WingResponse]:
    wings = service.list_wings(db, current_user=current_user, project_id=project_id)
    return [WingResponse.model_validate(w) for w in wings]


@router.post(
    "/{project_id}/wings/{wing_id}/floors",
    response_model=FloorResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_floor(
    project_id: uuid.UUID,
    wing_id: uuid.UUID,
    payload: FloorCreateRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> FloorResponse:
    floor = service.create_floor(
        db,
        admin_user=admin_user,
        project_id=project_id,
        wing_id=wing_id,
        payload=payload,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return FloorResponse.model_validate(floor)


@router.get(
    "/{project_id}/wings/{wing_id}/floors",
    response_model=list[FloorResponse],
)
def list_floors(
    project_id: uuid.UUID,
    wing_id: uuid.UUID,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[FloorResponse]:
    floors = service.list_floors(
        db, current_user=current_user, project_id=project_id, wing_id=wing_id
    )
    return [FloorResponse.model_validate(f) for f in floors]


@router.post(
    "/{project_id}/assignments",
    response_model=ProjectAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def assign_salesperson(
    project_id: uuid.UUID,
    payload: ProjectAssignmentRequest,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ProjectAssignmentResponse:
    assignment = service.assign_salesperson_to_project(
        db,
        admin_user=admin_user,
        project_id=project_id,
        target_user_id=payload.user_id,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
    return ProjectAssignmentResponse.model_validate(assignment)


@router.get("/{project_id}/assignments", response_model=list[ProjectAssignmentResponse])
def list_assignments(
    project_id: uuid.UUID,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[ProjectAssignmentResponse]:
    rows = service.list_project_assignments(
        db, admin_user=admin_user, project_id=project_id
    )
    return [ProjectAssignmentResponse.model_validate(row) for row in rows]


@router.delete(
    "/{project_id}/assignments/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_assignment(
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    request: Request,
    admin_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> None:
    service.remove_salesperson_from_project(
        db,
        admin_user=admin_user,
        project_id=project_id,
        target_user_id=user_id,
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
    )
