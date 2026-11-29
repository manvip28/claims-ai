"""ClaimLens AI FastAPI Application Entrypoint."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from backend.api.routers import claims, customer
from backend.config import MODEL_IDS
from backend.db.database import ROOT_DIR, engine, init_and_seed_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await init_and_seed_db()
    yield
    await engine.dispose()


app = FastAPI(
    title="ClaimLens AI — TPA Adjudication & Customer Policy Shield API",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(claims.router)
app.include_router(customer.router)


@app.get("/api/health")
async def health_check() -> dict:
    has_key = bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY"))
    return {
        "status": "ok",
        "gemini_api_key_configured": has_key,
        "models": MODEL_IDS,
    }


@app.get("/api/files/{bucket}/{filename}")
async def serve_pdf_file(bucket: str, filename: str) -> FileResponse:
    safe_name = Path(filename).name
    folder_map = {
        "samples": ROOT_DIR / "samples",
        "claims": ROOT_DIR / "uploads" / "claims",
        "policies": ROOT_DIR / "uploads" / "policies",
    }
    base_dir = folder_map.get(bucket)
    if not base_dir:
        raise HTTPException(status_code=400, detail="Invalid file bucket")
    file_path = base_dir / safe_name
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="PDF file not found")
    return FileResponse(file_path, media_type="application/pdf", filename=safe_name)
