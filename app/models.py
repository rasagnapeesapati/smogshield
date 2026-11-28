"""Pydantic schemas for SmogShield inputs, AQI data, and advisory outputs."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, validator


CommuteMode = Literal["car", "two_wheeler", "public_transit", "carpool", "walk_cycle", "remote"]
CookingFuel = Literal["lpg_gas", "electric_induction", "biomass_wood"]
HeatingType = Literal["none", "electric_space_heater", "gas_heater", "wood_coal_stove"]
BudgetTier = Literal["zero_cost", "low_budget", "moderate"]
RiskLevel = Literal["low", "moderate", "high", "very_high", "severe"]


def model_to_dict(instance: BaseModel) -> Dict[str, Any]:
    """Return a dict representation compatible with both Pydantic v1 and v2."""
    if hasattr(instance, "model_dump"):
        return instance.model_dump()  # type: ignore[no-any-return]
    return instance.dict()


def copy_model_with(instance: BaseModel, **updates: Any) -> Any:
    """Return a shallow copy with updated fields compatible with Pydantic v1 and v2."""
    if hasattr(instance, "model_copy"):
        return instance.model_copy(update=updates)
    return instance.copy(update=updates)


class HouseholdProfile(BaseModel):
    """Validated user context for generating tailored winter smog guidance."""

    city: str = Field(..., min_length=2, max_length=80, description="City or town name")
    household_size: int = Field(default=3, ge=1, le=15, description="Number of people in household")
    has_children: bool = Field(default=False, description="Whether children under 12 live in the home")
    has_seniors: bool = Field(default=False, description="Whether adults 65+ live in the home")
    respiratory_sensitivity: bool = Field(
        default=False,
        description="Whether anyone has asthma, COPD, or heightened smog sensitivity",
    )
    commute_mode: CommuteMode = Field(default="car", description="Primary daily commute mode")
    commute_km_per_day: float = Field(default=16.0, ge=0.0, le=200.0, description="Round-trip daily km")
    cooking_fuel: CookingFuel = Field(default="lpg_gas", description="Primary home cooking fuel")
    heating_type: HeatingType = Field(default="none", description="Winter home heating method")
    has_air_purifier: bool = Field(default=False, description="Whether home has a HEPA air purifier")
    budget_tier: BudgetTier = Field(default="low_budget", description="Preferred budget for IAQ hacks")
    lifestyle_notes: Optional[str] = Field(
        default="",
        max_length=240,
        description="Optional context such as outdoor exercise habits or school runs",
    )

    @validator("city")
    def clean_city(cls, value: str) -> str:
        """Normalize whitespace and enforce minimum city length."""
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("City name must contain at least 2 characters.")
        return cleaned

    @validator("lifestyle_notes")
    def clean_notes(cls, value: Optional[str]) -> str:
        """Normalize optional lifestyle notes."""
        if not value:
            return ""
        return " ".join(value.strip().split())


class AQIInfo(BaseModel):
    """Air quality snapshot for a location."""

    city: str
    resolved_location: str
    us_aqi: int = Field(..., ge=0, le=1000)
    pm25_ug_m3: float = Field(..., ge=0.0)
    pm10_ug_m3: float = Field(..., ge=0.0)
    category: str
    risk_level: RiskLevel
    source: Literal["open_meteo_live", "estimated_baseline"]


class RoutineItem(BaseModel):
    """Time-windowed low-emission daily routine recommendation."""

    time_window: str
    action: str
    why_it_helps: str


class IndoorHack(BaseModel):
    """Practical indoor air quality improvement hack."""

    title: str
    steps: str
    cost_tier: str
    estimated_pm25_drop_pct: int = Field(..., ge=0, le=95)


class SustainableAlternative(BaseModel):
    """Low-emission lifestyle swap with direct impact explanation."""

    current_habit: str
    sustainable_swap: str
    direct_impact: str
    co2e_saved_kg_per_week: float = Field(..., ge=0.0)


class ImpactSummary(BaseModel):
    """Quantified household impact from adopting the recommended plan."""

    baseline_indoor_pm25: float
    projected_indoor_pm25: float
    pm25_exposure_reduction_pct: int = Field(..., ge=0, le=95)
    weekly_co2e_saved_kg: float = Field(..., ge=0.0)
    annual_co2e_saved_kg: float = Field(..., ge=0.0)
    methodology_note: str


class AdvisoryResponse(BaseModel):
    """Complete response returned to the SmogShield frontend."""

    aqi: AQIInfo
    headline: str
    risk_summary: str
    daily_routine: List[RoutineItem]
    indoor_hacks: List[IndoorHack]
    sustainable_alternatives: List[SustainableAlternative]
    impact: ImpactSummary
    community_action: str
    generation_mode: Literal["gemini_live", "deterministic_fallback"]
    cached: bool = False
