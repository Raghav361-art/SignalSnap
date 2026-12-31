import math

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.dependencies import SessionDep, get_current_user
from app.models.lead import Lead
from app.models.user import User
from app.models.visitor import Visitor


router = APIRouter(
    prefix="/leads",
    tags=["Leads"],
)


VALID_STATUSES = {
    "new",
    "contacted",
    "qualified",
    "lost",
}

LEAD_SORT_COLUMNS = {
    "created_at": Lead.created_at,
    "score": Lead.score,
    "intent_level": Lead.intent_level,
    "status": Lead.status,
    "visitor_id": Lead.visitor_id,
}


class LeadStatusUpdate(BaseModel):
    status: str


@router.get("")
async def get_leads(
    db: SessionDep,
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    search: str | None = Query(None),
    status_filter: str | None = Query(None, alias="status"),
    intent_level: str | None = Query(None),
    sort: str = Query("created_at"),
    sort_dir: str = Query("desc"),
):
    filters = []
    needs_visitor_join = False

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        needs_visitor_join = True
        filters.append(
            or_(
                Lead.visitor_id.ilike(pattern),
                Visitor.company.ilike(pattern),
                Visitor.country.ilike(pattern),
            )
        )

    if status_filter:
        filters.append(Lead.status == status_filter)

    if intent_level:
        filters.append(Lead.intent_level == intent_level)

    count_query = select(func.count(Lead.id)).select_from(Lead)
    if needs_visitor_join:
        count_query = count_query.outerjoin(Lead.visitor)
    if filters:
        count_query = count_query.where(*filters)

    total = await db.scalar(count_query) or 0
    pages = max(1, math.ceil(total / limit))
    offset = (page - 1) * limit

    sort_col = LEAD_SORT_COLUMNS.get(sort, Lead.created_at)
    order_expr = sort_col.asc() if sort_dir == "asc" else sort_col.desc()

    query = (
        select(Lead)
        .options(
            selectinload(Lead.visitor),
        )
        .order_by(order_expr, Lead.id.desc())
        .offset(offset)
        .limit(limit)
    )
    if needs_visitor_join:
        query = query.outerjoin(Lead.visitor)
    if filters:
        query = query.where(*filters)

    result = await db.execute(query)
    leads = result.scalars().all()

    return {
        "items": [
            {
                "id": lead.id,
                "visitor_id": lead.visitor_id,
                "score": lead.score,
                "intent_level": lead.intent_level,
                "score_breakdown": lead.score_breakdown,
                "status": lead.status,
                "company": lead.visitor.company if lead.visitor else None,
                "country": lead.visitor.country if lead.visitor else None,
                "created_at": lead.created_at,
            }
            for lead in leads
        ],
        "total": total,
        "page": page,
        "limit": limit,
        "pages": pages,
    }


@router.get("/{lead_id}")
async def get_lead(
    lead_id: int,
    db: SessionDep,
    current_user: User = Depends(get_current_user)
):
    result = await db.execute(
        select(Lead)
        .options(
            selectinload(Lead.visitor).selectinload(
                Visitor.events
            ),
            selectinload(Lead.visitor).selectinload(
                Visitor.sessions
            ),
        )
        .where(Lead.id == lead_id)
    )

    lead = result.scalar_one_or_none()

    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lead not found",
        )

    return lead


@router.patch("/{lead_id}/status")
async def update_lead_status(
    lead_id: int,
    payload: LeadStatusUpdate,
    db: SessionDep,
    current_user: User = Depends(get_current_user)
):
    if payload.status not in VALID_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "Invalid status",
                "valid_statuses": sorted(VALID_STATUSES),
            },
        )

    result = await db.execute(
        select(Lead).where(Lead.id == lead_id)
    )

    lead = result.scalar_one_or_none()

    if lead is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Lead not found",
        )

    lead.status = payload.status

    await db.commit()
    await db.refresh(lead)

    return lead