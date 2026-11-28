"""FastAPI entrypoint for SmogShield."""

import logging
from pathlib import Path
from typing import Awaitable, Callable, Dict, Union
from fastapi import FastAPI, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.models import AQIInfo, AdvisoryResponse, HouseholdProfile
from app.services.aqi_service import fetch_city_aqi
from app.services.gemini_service import generate_advisory
from app.services.impact_calculator import calculate_household_impact

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title="SmogShield API",
    description="GenAI-powered winter smog & urban air quality assistant for families and communities.",
    version="1.0.0",
)


@app.middleware("http")
async def add_security_headers(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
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


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Prevent internal stack traces from leaking to clients."""
    logger.error("Unhandled error on %s: %s", request.url.path, type(exc).__name__)
    return JSONResponse(status_code=500, content={"detail": "An unexpected error occurred."})


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
async def serve_index() -> FileResponse:
    """Serve the accessible single-page frontend."""
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/health")
async def health_check() -> Dict[str, Union[str, bool]]:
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
