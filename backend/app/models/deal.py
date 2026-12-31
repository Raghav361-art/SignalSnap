from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Deal(Base):
    __tablename__ = "deals"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    company: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    value: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    stage: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="lead",
        index=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="open",
        index=True,
    )

    owner_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default="Unassigned",
    )

    contact: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        default="Primary Contact",
    )

    next_step: Mapped[str] = mapped_column(
        String(1024),
        nullable=False,
        default="Confirm next milestone and timeline with buyer.",
    )

    stage_entered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    activity: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
