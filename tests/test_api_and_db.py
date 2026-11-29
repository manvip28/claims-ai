"""Integration tests for Async SQLite DB seeding, FastAPI catalog, and Customer Cost Simulator API."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from backend.db.database import engine, init_and_seed_db
from backend.main import app


@pytest.mark.asyncio
async def test_db_seed_and_fastapi_endpoints():
    await init_and_seed_db()
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            h_res = await ac.get("/api/health")
            assert h_res.status_code == 200
            assert h_res.json()["status"] == "ok"

            cat_res = await ac.get("/api/customer/catalog")
            assert cat_res.status_code == 200
            cat_data = cat_res.json()
            assert len(cat_data["policies"]) >= 3
            assert len(cat_data["hospitals"]) >= 2

            samples_res = await ac.get("/api/claims/samples")
            assert samples_res.status_code == 200
            samples_list = samples_res.json()["samples"]
            assert len(samples_list) == 4
            assert all(s["exists"] for s in samples_list)

            sim_res = await ac.post(
                "/api/customer/simulate",
                json={
                    "policy_id": "POL_GOLD_5L",
                    "hospital_id": "APOLLO_METRO_01",
                    "planned_procedure_name": "Laparoscopic Appendectomy",
                    "icd10_code": "K35.80",
                    "stay_days": 3,
                    "estimated_total_bill": 150000,
                    "chosen_daily_room_rent": 10000,
                },
            )
            assert sim_res.status_code == 200
            sim_json = sim_res.json()
            assert sim_json["eligible_daily_room_limit"] == 5000
            assert sim_json["extra_penalty_from_room_upgrade"] > 40000
    finally:
        await engine.dispose()
