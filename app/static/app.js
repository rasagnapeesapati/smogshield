"use strict";

const PRESETS = {
  delhi: {
    city: "Delhi",
    household_size: 4,
    commute_mode: "car",
    commute_km_per_day: 20,
    cooking_fuel: "lpg_gas",
    heating_type: "electric_space_heater",
    budget_tier: "low_budget",
    has_children: true,
    has_seniors: true,
    respiratory_sensitivity: false,
    has_air_purifier: false,
    lifestyle_notes: "Morning school run at 7:45 AM; grandparents take short walks."
  },
  lahore: {
    city: "Lahore",
    household_size: 2,
    commute_mode: "remote",
    commute_km_per_day: 0,
    cooking_fuel: "lpg_gas",
    heating_type: "gas_heater",
    budget_tier: "zero_cost",
    has_children: false,
    has_seniors: true,
    respiratory_sensitivity: true,
    has_air_purifier: false,
    lifestyle_notes: "Managing asthma on a tight budget without a commercial purifier."
  },
  london: {
    city: "London",
    household_size: 1,
    commute_mode: "public_transit",
    commute_km_per_day: 14,
    cooking_fuel: "electric_induction",
    heating_type: "electric_space_heater",
    budget_tier: "moderate",
    has_children: false,
    has_seniors: false,
    respiratory_sensitivity: false,
    has_air_purifier: true,
    lifestyle_notes: "Evening outdoor runner looking for low-smog timing."
  }
};

function clearElement(el) {
  while (el.firstChild) {
    el.removeChild(el.firstChild);
  }
}

function createItemBox(titleText, bodyLines, metaText) {
  const box = document.createElement("div");
  box.className = "item-box";

  const title = document.createElement("h4");
  title.textContent = titleText;
  box.appendChild(title);

  bodyLines.forEach((line) => {
    const p = document.createElement("p");
    p.textContent = line;
    box.appendChild(p);
  });

  if (metaText) {
    const meta = document.createElement("p");
    meta.className = "item-meta";
    meta.textContent = metaText;
    box.appendChild(meta);
  }

  return box;
}

async function checkEngineStatus() {
  const statusEl = document.getElementById("engine-status");
  try {
    const res = await fetch("/health");
    const data = await res.json();
    statusEl.textContent = data.gemini_configured
      ? `Gemini Live (${data.model})`
      : "Demo Mode (Set GEMINI_API_KEY for Live AI)";
  } catch {
    statusEl.textContent = "Offline";
  }
}

function applyPreset(key) {
  const preset = PRESETS[key];
  if (!preset) return;

  document.getElementById("city").value = preset.city;
  document.getElementById("city").setAttribute("aria-invalid", "false");
  document.getElementById("household_size").value = preset.household_size;
  document.getElementById("commute_mode").value = preset.commute_mode;
  document.getElementById("commute_km_per_day").value = preset.commute_km_per_day;
  document.getElementById("cooking_fuel").value = preset.cooking_fuel;
  document.getElementById("heating_type").value = preset.heating_type;
  document.getElementById("budget_tier").value = preset.budget_tier;
  document.getElementById("has_children").checked = preset.has_children;
  document.getElementById("has_seniors").checked = preset.has_seniors;
  document.getElementById("respiratory_sensitivity").checked = preset.respiratory_sensitivity;
  document.getElementById("has_air_purifier").checked = preset.has_air_purifier;
  document.getElementById("lifestyle_notes").value = preset.lifestyle_notes;
}

function renderAdvisory(data) {
  document.getElementById("empty-state").hidden = true;
  document.getElementById("advisory-output").hidden = false;

  const badge = document.getElementById("aqi-badge");
  badge.textContent = `US AQI ${data.aqi.us_aqi} · ${data.aqi.category}`;
  badge.className = "badge";
  if (data.aqi.risk_level === "very_high" || data.aqi.risk_level === "severe" || data.aqi.risk_level === "high") {
    badge.classList.add("badge-danger");
  } else if (data.aqi.risk_level === "low") {
    badge.classList.add("badge-ok");
  }

  const modeBadge = document.getElementById("mode-badge");
  modeBadge.textContent = data.generation_mode === "gemini_live" ? "Gemini Live" : "Deterministic Fallback";

  const sourceLabel = data.aqi.source === "open_meteo_live" ? "Live Open-Meteo AQI" : "Winter Baseline Estimate";
  document.getElementById("aqi-source").textContent =
    `${data.aqi.resolved_location} · PM2.5: ${data.aqi.pm25_ug_m3} µg/m³ · ${sourceLabel}`;

  document.getElementById("advisory-headline").textContent = data.headline;
  document.getElementById("advisory-risk").textContent = data.risk_summary;

  document.getElementById("metric-pm25-pct").textContent = `-${data.impact.pm25_exposure_reduction_pct}%`;
  document.getElementById("metric-pm25-range").textContent =
    `Indoor PM2.5: ${data.impact.baseline_indoor_pm25} → ${data.impact.projected_indoor_pm25} µg/m³`;

  document.getElementById("metric-co2-week").textContent = `${data.impact.weekly_co2e_saved_kg} kg`;
  document.getElementById("metric-co2-year").textContent =
    `~${data.impact.annual_co2e_saved_kg} kg CO₂e/year avoided`;

  const routineList = document.getElementById("routine-list");
  clearElement(routineList);
  data.daily_routine.forEach((item) => {
    routineList.appendChild(
      createItemBox(item.time_window, [item.action], `Why it helps: ${item.why_it_helps}`)
    );
  });

  const hacksList = document.getElementById("hacks-list");
  clearElement(hacksList);
  data.indoor_hacks.forEach((hack) => {
    hacksList.appendChild(
      createItemBox(
        hack.title,
        [hack.steps],
        `Cost: ${hack.cost_tier} · Est. PM2.5 drop: ~${hack.estimated_pm25_drop_pct}%`
      )
    );
  });

  const altList = document.getElementById("alternatives-list");
  clearElement(altList);
  data.sustainable_alternatives.forEach((alt) => {
    altList.appendChild(
      createItemBox(
        alt.sustainable_swap,
        [`Replaces: ${alt.current_habit}`, `Direct Impact: ${alt.direct_impact}`],
        `Saves ~${alt.co2e_saved_kg_per_week} kg CO₂e/week`
      )
    );
  });

  document.getElementById("methodology-note").textContent = data.impact.methodology_note;
  document.getElementById("community-action").textContent = data.community_action;
}

document.addEventListener("DOMContentLoaded", () => {
  checkEngineStatus();

  document.querySelectorAll("[data-preset]").forEach((btn) => {
    btn.addEventListener("click", () => applyPreset(btn.dataset.preset));
  });

  const form = document.getElementById("advisory-form");
  const cityInput = document.getElementById("city");
  const submitBtn = document.getElementById("submit-btn");
  const errorEl = document.getElementById("form-error");
  const resultsRegion = document.getElementById("results-region");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errorEl.hidden = true;

    const city = cityInput.value.trim();
    if (city.length < 2) {
      cityInput.setAttribute("aria-invalid", "true");
      errorEl.textContent = "Please enter a valid city name (at least 2 characters).";
      errorEl.hidden = false;
      cityInput.focus();
      return;
    }
    cityInput.setAttribute("aria-invalid", "false");

    const payload = {
      city,
      household_size: Number(document.getElementById("household_size").value) || 1,
      commute_mode: document.getElementById("commute_mode").value,
      commute_km_per_day: Number(document.getElementById("commute_km_per_day").value) || 0,
      cooking_fuel: document.getElementById("cooking_fuel").value,
      heating_type: document.getElementById("heating_type").value,
      budget_tier: document.getElementById("budget_tier").value,
      has_children: document.getElementById("has_children").checked,
      has_seniors: document.getElementById("has_seniors").checked,
      respiratory_sensitivity: document.getElementById("respiratory_sensitivity").checked,
      has_air_purifier: document.getElementById("has_air_purifier").checked,
      lifestyle_notes: document.getElementById("lifestyle_notes").value.trim()
    };

    submitBtn.disabled = true;
    submitBtn.textContent = "Analyzing AQI & Generating Plan…";
    resultsRegion.setAttribute("aria-busy", "true");

    try {
      const res = await fetch("/api/advise", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      if (!res.ok) {
        throw new Error(`Request failed with status ${res.status}`);
      }
      const data = await res.json();
      renderAdvisory(data);
    } catch {
      errorEl.textContent = "Could not generate advisory right now. Please check your inputs and try again.";
      errorEl.hidden = false;
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Generate SmogShield Plan";
      resultsRegion.setAttribute("aria-busy", "false");
    }
  });
});
