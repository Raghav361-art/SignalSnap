import math

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.dependencies import SessionDep, get_current_user
from app.models.user import User
from app.models.visitor import Visitor


router = APIRouter(
    prefix="/visitors",
    tags=["Visitors"],
)

VISITOR_SORT_COLUMNS = {
    "last_seen": Visitor.last_seen,
    "first_seen": Visitor.first_seen,
    "anonymous_id": Visitor.anonymous_id,
    "company": Visitor.company,
}


@router.get("")
async def get_visitors(
    db: SessionDep,
    current_user: User = Depends(get_current_user),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    search: str | None = Query(None),
    sort: str = Query("last_seen"),
    sort_dir: str = Query("desc"),
):
    filters = []
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                Visitor.anonymous_id.ilike(pattern),
                Visitor.company.ilike(pattern),
                Visitor.country.ilike(pattern),
                Visitor.ip.ilike(pattern),
            )
        )

    count_query = select(func.count()).select_from(Visitor)
    if filters:
        count_query = count_query.where(*filters)

    total = await db.scalar(count_query) or 0
    pages = max(1, math.ceil(total / limit))
    offset = (page - 1) * limit

    sort_col = VISITOR_SORT_COLUMNS.get(sort, Visitor.last_seen)
    order_expr = sort_col.asc() if sort_dir == "asc" else sort_col.desc()

    query = (
        select(Visitor)
        .options(
            selectinload(Visitor.sessions),
            selectinload(Visitor.events),
        )
        .order_by(order_expr, Visitor.id.desc())
        .offset(offset)
        .limit(limit)
    )
    if filters:
        query = query.where(*filters)

    result = await db.execute(query)
    visitors = result.scalars().unique().all()

    return {
        "items": visitors,
        "total": total,
        "page": page,
        "limit": limit,
        "pages": pages,
    }


@router.get("/{anonymous_id}")
async def get_visitor(
    anonymous_id: str,
    db: SessionDep,
    current_user: User = Depends(get_current_user)
):
    result = await db.execute(
        select(Visitor)
        .options(
            selectinload(Visitor.sessions),
            selectinload(Visitor.events),
            selectinload(Visitor.leads),
        )
        .where(Visitor.anonymous_id == anonymous_id)
    )

    visitor = result.scalar_one_or_none()

    if visitor is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Visitor not found",
        )

    return visitor