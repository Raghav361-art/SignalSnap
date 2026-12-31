from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from app.dependencies import SessionDep, get_current_user
from app.models.deal import Deal
from app.models.user import User
from app.schemas.deal import DealCreate, DealResponse, DealUpdate

router = APIRouter(
    prefix="/deals",
    tags=["Deals"],
)

STAGE_LABELS = {
    "lead": "Lead",
    "qualified": "Qualified",
    "proposal": "Proposal",
    "negotiation": "Negotiation",
    "won": "Won",
}


@router.get("", response_model=list[DealResponse])
async def get_deals(
    db: SessionDep,
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(Deal).order_by(Deal.created_at.desc(), Deal.id.desc())
    )
    return result.scalars().all()


@router.post("", response_model=DealResponse, status_code=status.HTTP_201_CREATED)
async def create_deal(
    payload: DealCreate,
    db: SessionDep,
    current_user: User = Depends(get_current_user),
):
    now = datetime.now(timezone.utc)
    deal_status = "won" if payload.stage == "won" else "open"
    stage_label = STAGE_LABELS.get(payload.stage, payload.stage.title())

    deal = Deal(
        name=payload.name.strip(),
        company=payload.company.strip(),
        value=payload.value,
        stage=payload.stage,
        status=deal_status,
        owner_name=payload.owner_name.strip() or "Unassigned",
        contact=payload.contact.strip() or "Primary Contact",
        next_step=payload.next_step.strip() or "Confirm next milestone and timeline with buyer.",
        stage_entered_at=now,
        activity=[
            {
                "text": f"Created in {stage_label}",
                "time": now.isoformat(),
            }
        ],
        created_at=now,
    )

    db.add(deal)
    await db.commit()
    await db.refresh(deal)
    return deal


@router.patch("/{deal_id}", response_model=DealResponse)
async def update_deal(
    deal_id: int,
    payload: DealUpdate,
    db: SessionDep,
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Deal).where(Deal.id == deal_id))
    deal = result.scalar_one_or_none()

    if deal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deal not found",
        )

    now = datetime.now(timezone.utc)
    data = payload.model_dump(exclude_unset=True)

    if "stage" in data and data["stage"] != deal.stage:
        prev_label = STAGE_LABELS.get(deal.stage, deal.stage.title())
        next_label = STAGE_LABELS.get(data["stage"], data["stage"].title())
        deal.stage = data["stage"]
        deal.stage_entered_at = now
        if deal.status != "lost":
            deal.status = "won" if data["stage"] == "won" else "open"

        if "activity" not in data:
            current_activity = list(deal.activity or [])
            current_activity.insert(
                0,
                {
                    "text": f"Moved from {prev_label} to {next_label}",
                    "time": now.isoformat(),
                },
            )
            deal.activity = current_activity

    for field in ("name", "company", "value", "status", "owner_name", "contact", "next_step", "activity"):
        if field in data:
            setattr(deal, field, data[field])

    await db.commit()
    await db.refresh(deal)
    return deal


@router.delete("/{deal_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_deal(
    deal_id: int,
    db: SessionDep,
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(select(Deal).where(Deal.id == deal_id))
    deal = result.scalar_one_or_none()

    if deal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deal not found",
        )

    await db.delete(deal)
    await db.commit()
