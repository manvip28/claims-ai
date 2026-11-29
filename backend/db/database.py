"""Async database engine, session factory, and automatic master-data seeder.
Defaults locally to SQLite (`sqlite+aiosqlite`) and swaps cleanly to PostgreSQL
(`postgresql+asyncpg`) via DATABASE_URL in `.env`.
"""

from __future__ import annotations

import json
import os
from collections.abc import AsyncGenerator
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.db.models import Base, HospitalTariffModel, PolicyModel

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT_DIR / "backend" / "engine" / "data"
DEFAULT_DB_PATH = ROOT_DIR / "claimlens.db"

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite+aiosqlite:///{DEFAULT_DB_PATH.as_posix()}",
)

engine = create_async_engine(DATABASE_URL, echo=False, future=True)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def init_and_seed_db() -> None:
    """Create schema tables if missing and seed default policies & hospital tariffs."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    policies_file = DATA_DIR / "policies.json"
    tariffs_file = DATA_DIR / "hospital_tariffs.json"

    async with AsyncSessionLocal() as session:
        if policies_file.exists():
            raw_policies = json.loads(policies_file.read_text(encoding="utf-8")).get("policies", {})
            for pid, pdata in raw_policies.items():
                existing = await session.scalar(select(PolicyModel).where(PolicyModel.id == pid))
                if not existing:
                    session.add(
                        PolicyModel(
                            id=pid,
                            source_type="seeded",
                            policy_name=pdata["policy_name"],
                            insurer=pdata["insurer"],
                            base_sum_insured=float(pdata["base_sum_insured"]),
                            available_sum_insured=float(pdata["available_sum_insured"]),
                            inception_date=pdata["policy_inception_date"],
                            rules_payload=pdata,
                        )
                    )

        if tariffs_file.exists():
            raw_hospitals = json.loads(tariffs_file.read_text(encoding="utf-8")).get("hospitals", {})
            for hid, hdata in raw_hospitals.items():
                existing_h = await session.scalar(
                    select(HospitalTariffModel).where(HospitalTariffModel.id == hid)
                )
                if not existing_h:
                    session.add(
                        HospitalTariffModel(
                            id=hid,
                            hospital_name=hdata["hospital_name"],
                            network_tier=hdata["network_tier"],
                            rules_payload=hdata,
                        )
                    )

        await session.commit()
