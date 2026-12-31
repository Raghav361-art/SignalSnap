from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.lead import Lead
from app.models.visitor import Visitor
from app.services.routing import route_lead
from app.services.scoring import calculate_intent_score


LEAD_THRESHOLD = settings.LEAD_SCORE_THRESHOLD
LEAD_DEDUP_WINDOW = timedelta(hours=24)


async def process_lead(
    db: AsyncSession,
    visitor_id: str,
    now: datetime | None = None,
) -> dict:
    """
    Calculate score and create/update a lead when the threshold is reached.
    """

    current_time = now or datetime.now(timezone.utc)

    scoring = await calculate_intent_score(
        db=db,
        visitor_id=visitor_id,
        now=current_time,
    )

    score = scoring["score"]
    intent_level = scoring["intent_level"]
    breakdown = scoring["breakdown"]

    if score < LEAD_THRESHOLD:
        return {
            "created": False,
            "score": score,
            "intent_level": intent_level,
            "breakdown": breakdown,
        }

    result = await db.execute(
        select(Lead)
        .where(Lead.visitor_id == visitor_id)
        .order_by(Lead.created_at.desc())
    )

    existing = result.scalars().first()

    if existing is not None:
        created_at = existing.created_at

        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)

        if current_time - created_at < LEAD_DEDUP_WINDOW:
            existing.score = score
            existing.intent_level = intent_level
            existing.score_breakdown = breakdown

            await db.flush()

            return {
                "created": False,
                "score": score,
                "intent_level": intent_level,
                "breakdown": breakdown,
                "lead_id": existing.id,
            }

    visitor_result = await db.execute(
        select(Visitor).where(
            Visitor.anonymous_id == visitor_id
        )
    )
    visitor = visitor_result.scalar_one_or_none()

    lead = Lead(
        visitor_id=visitor_id,
        score=score,
        intent_level=intent_level,
        score_breakdown=breakdown,
        status="new",
        created_at=current_time,
    )

    db.add(lead)
    await db.flush()

    await route_lead(
        db=db,
        payload={
            "visitor_id": visitor_id,
            "company": visitor.company if visitor else None,
            "country": visitor.country if visitor else None,
            "intent": intent_level,
            "score": score,
            "breakdown": breakdown,
        },
    )

    return {
        "created": True,
        "score": score,
        "intent_level": intent_level,
        "breakdown": breakdown,
        "lead_id": lead.id,
    }


async def decay_lead_scores(
    db: AsyncSession,
    now: datetime | None = None,
) -> int:
    """
    Recalculate score, intent_level, and score_breakdown for existing leads
    so inactivity decay applies even when no new events arrive.

    Returns the number of leads whose score, intent level, or breakdown changed.
    """

    current_time = now or datetime.now(timezone.utc)

    result = await db.execute(select(Lead))
    leads = result.scalars().all()

    updated = 0

    for lead in leads:
        scoring = await calculate_intent_score(
            db=db,
            visitor_id=lead.visitor_id,
            now=current_time,
        )

        new_score = scoring["score"]
        new_intent = scoring["intent_level"]
        new_breakdown = scoring["breakdown"]

        if (
            lead.score != new_score
            or lead.intent_level != new_intent
            or lead.score_breakdown != new_breakdown
        ):
            lead.score = new_score
            lead.intent_level = new_intent
            lead.score_breakdown = new_breakdown
            updated += 1

    if updated > 0:
        await db.flush()

    return updated