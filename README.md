# SmogShield — GenAI Winter Smog & Urban Air Quality Assistant

SmogShield is a lightweight, accessible web application powered by the **Google Gemini API** and **Open-Meteo Air Quality Data** that helps families and communities navigate severe winter smog and urban air pollution with personalized, low-emission daily routines, indoor air quality (IAQ) hacks, and quantified impact explanations.

---

## 1. Chosen Vertical

**Climate Resilience & Public Health — Urban Winter Smog Navigation for Families & Communities.**

Winter temperature inversions trap PM2.5, PM10, and combustion emissions near ground level, disproportionately affecting children, older adults, and people with respiratory conditions. SmogShield translates complex AQI readings into actionable, budget-aware household decisions.

---

## 2. Approach and Logic

SmogShield combines **deterministic environmental modeling** with **context-aware GenAI synthesis**:

1. **Location & AQI Resolution (`app/services/aqi_service.py`)**:
   - Resolves the user's city via Open-Meteo Geocoding and fetches live `us_aqi`, `pm2_5`, and `pm10` values.
   - Applies an in-memory TTL cache (default 15 minutes) to minimize redundant network calls.
   - Falls back to curated winter-smog baselines when offline so the assistant remains usable anywhere.
2. **Quantified Impact Engine (`app/services/impact_calculator.py`)**:
   - Computes baseline indoor PM2.5 using outdoor-to-indoor infiltration ratios (`0.45` with HEPA purifier, `0.62` without) plus indoor cooking/heating source loads.
   - Estimates expected indoor PM2.5 reduction (%) from sealing drafts, timed midday ventilation, wet mopping, and HEPA or DIY MERV-13 box-fan filtration.
   - Calculates weekly and annual CO₂e savings (kg) from commute shifts (5-day workweek) and cleaner cooking/heating habits.
3. **Gemini Advisory Synthesis (`app/services/gemini_service.py`)**:
   - Sends the validated household profile, live AQI, and pre-computed impact metrics to `gemini-2.5-flash` (`google-genai` SDK) with `response_mime_type="application/json"` to produce structured, personalized recommendations.
   - Caches responses by `(profile, 25-point AQI bucket)` and includes a deterministic fallback when `GEMINI_API_KEY` is not set.

---

## 3. How the Solution Works

### Architecture
- **Backend**: FastAPI (`app/main.py`) with Pydantic input validation (`app/models.py`) and defensive HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Content-Security-Policy`, `Referrer-Policy`).
- **Frontend**: Semantic, WCAG-aligned HTML5, high-contrast CSS, and XSS-safe vanilla JavaScript (`app/static/`) using `textContent` DOM rendering, skip links, `aria-live` updates, and `prefers-reduced-motion` support.
- **Endpoints**:
  - `GET /` — Accessible web interface with quick-fill demo presets
  - `GET /health` — Engine status (live Gemini vs. demo fallback, never exposes secrets)
  - `GET /api/aqi?city=<name>` — Live or baseline AQI snapshot
  - `POST /api/advise` — Full personalized routine, IAQ hacks, sustainable swaps, and quantified impact

### Local Setup & Running

```bash
# 1. Clone your single-branch repository and enter the folder
cd smogshield

# 2. Create a virtual environment and install dependencies
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 3. Configure your Gemini API key
cp .env.example .env
# Edit .env and set GEMINI_API_KEY=your_actual_key

# 4. Run the server
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000` in your browser.

### Running Tests

```bash
pytest -v
# or using Python's built-in unittest runner:
python -m unittest discover -s tests -v
```

---

## 4. Assumptions Made

1. **Indoor Infiltration Ratios**: Assumes typical urban residential window/door leakage yields an indoor-to-outdoor PM2.5 ratio of `0.62` without a purifier and `0.45` with an active HEPA unit.
2. **Workweek Commute Baseline**: Weekly CO₂e savings assume a 5-day commute week and a partial shift (60% of trips) from private car/two-wheeler to public transit or carpooling.
3. **AQI Fallback**: If the Open-Meteo API is unreachable or a city cannot be geocoded, SmogShield uses representative winter-smog baselines and labels the source transparently as `estimated_baseline`.
4. **Advisory Scope**: SmogShield provides environmental and lifestyle guidance, not medical diagnosis; households with severe respiratory symptoms are advised to consult healthcare professionals.
