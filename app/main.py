"""FastAPI entrypoint for SmogShield."""

from pathlib import Path
from fastapi import FastAPI, Query, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.models import AQIInfo, AdvisoryResponse, HouseholdProfile
from app.services.aqi_service import fetch_city_aqi
from app.services.gemini_service import generate_advisory
from app.services.impact_calculator import calculate_household_impact

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title="SmogShield API",
    description="GenAI-powered winter smog & urban air quality assistant for families and communities.",
    version="1.0.0",
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Attach defensive HTTP security headers to all responses."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; "
        "img-src 'self' data:; "
        "connect-src 'self';"
    )
    return response


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def serve_index() -> FileResponse:
    """Serve the accessible single-page frontend."""
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/health")
async def health_check() -> dict:
    """Health check endpoint without exposing secrets."""
    return {
        "status": "ok",
        "gemini_configured": settings.has_gemini_key,
        "model": settings.gemini_model,
    }


@app.get("/api/aqi", response_model=AQIInfo)
async def get_aqi(
    city: str = Query(..., min_length=2, max_length=80, description="City name to look up"),
) -> AQIInfo:
    """Fetch live or fallback AQI for a city."""
    return await fetch_city_aqi(city)


@app.post("/api/advise", response_model=AdvisoryResponse)
async def create_advisory(profile: HouseholdProfile) -> AdvisoryResponse:
    """Generate a personalized winter smog routine, indoor hacks, and impact breakdown."""
    aqi = await fetch_city_aqi(profile.city)
    impact = calculate_household_impact(profile, aqi)
    return await generate_advisory(profile, aqi, impact)
