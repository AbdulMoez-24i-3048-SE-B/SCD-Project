"""Card store: Postgres (or SQLite in tests) for cards, Qdrant for chunk vectors."""
from __future__ import annotations

import os
from datetime import UTC, date, datetime

from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Integer, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

KB_DATABASE_URL = os.getenv("KB_DATABASE_URL", "sqlite:///./kb.db")


class Base(DeclarativeBase):
    pass


class Card(Base):
    __tablename__ = "cards"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    one_liner: Mapped[str] = mapped_column(Text, default="")
    problem: Mapped[str] = mapped_column(Text, default="")
    customer: Mapped[str] = mapped_column(Text, default="")
    niche_tags: Mapped[list] = mapped_column(JSON, default=list)
    niche_id: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    stage: Mapped[str] = mapped_column(String(20), default="unknown")
    funding_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(30), default="web", index=True)  # platform it was first seen on
    kind: Mapped[str] = mapped_column(String(20), default="product")  # product | complaint | discussion
    text: Mapped[str] = mapped_column(Text, default="")
    counts: Mapped[dict] = mapped_column(JSON, default=dict)
    published_at: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    fetched_at: Mapped[date] = mapped_column(Date)
    canonical_url: Mapped[str] = mapped_column(String(600), unique=True)


class CardSource(Base):
    __tablename__ = "card_sources"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    card_id: Mapped[str] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"), index=True)
    platform: Mapped[str] = mapped_column(String(30), index=True)
    external_id: Mapped[str] = mapped_column(String(80), unique=True)
    url: Mapped[str] = mapped_column(String(600))
    fetched_at: Mapped[date] = mapped_column(Date)


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[str] = mapped_column(String(60), primary_key=True)  # card_x#c0
    card_id: Mapped[str] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)


class Niche(Base):
    __tablename__ = "niches"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    size: Mapped[int] = mapped_column(Integer, default=0)
    trend_slope: Mapped[float] = mapped_column(Float, default=0.0)
    trend: Mapped[str] = mapped_column(String(20), default="flat")  # rising | flat | saturated
    keywords: Mapped[list] = mapped_column(JSON, default=list)
    gaps: Mapped[list] = mapped_column(JSON, default=list)


class NicheStat(Base):
    __tablename__ = "niche_stats"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    niche_id: Mapped[str] = mapped_column(ForeignKey("niches.id", ondelete="CASCADE"), index=True)
    month: Mapped[str] = mapped_column(String(7))  # YYYY-MM
    launches: Mapped[int] = mapped_column(Integer, default=0)
    mentions: Mapped[int] = mapped_column(Integer, default=0)


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"
    run_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    source: Mapped[str] = mapped_column(String(40))
    added: Mapped[int] = mapped_column(Integer, default=0)
    dropped: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))


engine = create_engine(
    KB_DATABASE_URL,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False} if KB_DATABASE_URL.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def init_db() -> None:
    Base.metadata.create_all(engine)


def session() -> Session:
    return SessionLocal()


def all_chunks(s: Session) -> list[tuple[str, str, str]]:
    return [(c.id, c.card_id, c.text) for c in s.scalars(select(Chunk))]
