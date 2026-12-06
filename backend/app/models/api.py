"""Imported API documents and the endpoints parsed from them."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class ApiSpec(Base):
    __tablename__ = "api_specs"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("test_projects.id"))
    name: Mapped[str] = mapped_column(String(200))
    source_type: Mapped[str] = mapped_column(String(16))
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    error_message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )

    endpoints: Mapped[list[ApiEndpoint]] = relationship(
        back_populates="spec",
        cascade="all, delete-orphan",
    )


class ApiEndpoint(Base):
    __tablename__ = "api_endpoints"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("test_projects.id"))
    spec_id: Mapped[int | None] = mapped_column(ForeignKey("api_specs.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    method: Mapped[str] = mapped_column(String(16))
    path: Mapped[str] = mapped_column(String(500))
    description: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(Text, default="[]")
    request_body: Mapped[str] = mapped_column(Text, default="{}")
    responses: Mapped[str] = mapped_column(Text, default="[]")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
    )

    spec: Mapped[ApiSpec | None] = relationship(back_populates="endpoints")
    parameters: Mapped[list[ApiParameter]] = relationship(
        back_populates="endpoint",
        cascade="all, delete-orphan",
    )


class ApiParameter(Base):
    __tablename__ = "api_parameters"

    id: Mapped[int] = mapped_column(primary_key=True)
    endpoint_id: Mapped[int] = mapped_column(ForeignKey("api_endpoints.id"))
    location: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(200))
    required: Mapped[bool] = mapped_column(Boolean, default=False)
    schema_type: Mapped[str] = mapped_column(String(100), default="")
    description: Mapped[str] = mapped_column(Text, default="")

    endpoint: Mapped[ApiEndpoint] = relationship(back_populates="parameters")
