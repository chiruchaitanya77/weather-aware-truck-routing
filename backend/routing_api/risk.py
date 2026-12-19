"""Weather risk classification, exactly as specified in the assessment.

Levels: 0 Low, 1 Moderate, 2 High, 3 Severe, 4 No Travel.

Threshold table (lower bound inclusive, upper bound exclusive, except the
top Severe band which includes its upper value because No Travel starts
strictly above it for rain and snow):

    Wind mph : <25 Low, 25-34 Moderate, 35-44 High, 45-54 Severe, >=55 No Travel
    Rain in/hr: <0.10 Low, 0.10-0.25 Moderate, 0.25-0.50 High,
                0.50-1.00 Severe, >1.00 No Travel
    Snow in/hr: <0.5 Low, 0.5-1.0 Moderate, 1.0-2.0 High,
                2.0-3.0 Severe, >3.0 No Travel

Load rules:
    wind >= 55 mph                      -> No Travel for any load
    45-54 mph and load > 30,000 lb      -> No Travel
    35-44 mph and load > 40,000 lb      -> Severe (upgrades High)
"""

RISK_LABELS = ["Low", "Moderate", "High", "Severe", "No Travel"]
RISK_COLORS = ["#22c55e", "#eab308", "#f97316", "#ef4444", "#7c3aed"]


def wind_level(wind_mph: float) -> int:
    if wind_mph >= 55:
        return 4
    if wind_mph >= 45:
        return 3
    if wind_mph >= 35:
        return 2
    if wind_mph >= 25:
        return 1
    return 0


def rain_level(rain_in_hr: float) -> int:
    if rain_in_hr > 1.00:
        return 4
    if rain_in_hr >= 0.50:
        return 3
    if rain_in_hr >= 0.25:
        return 2
    if rain_in_hr >= 0.10:
        return 1
    return 0


def snow_level(snow_in_hr: float) -> int:
    if snow_in_hr > 3.0:
        return 4
    if snow_in_hr >= 2.0:
        return 3
    if snow_in_hr >= 1.0:
        return 2
    if snow_in_hr >= 0.5:
        return 1
    return 0


def classify(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> dict:
    """Return overall risk plus the per-condition breakdown and load effect."""
    wind = wind_level(wind_mph)
    rain = rain_level(rain_in_hr)
    snow = snow_level(snow_in_hr)
    level = max(wind, rain, snow)
    load_note = None

    if wind_mph >= 55:
        level = 4
        load_note = "Wind at or above 55 mph: No Travel for any load."
    elif 45 <= wind_mph < 55 and load_lb > 30000:
        level = 4
        load_note = "Wind 45-54 mph with load over 30,000 lb: No Travel."
    elif 35 <= wind_mph < 45 and load_lb > 40000:
        if level < 3:
            level = 3
        load_note = "Wind 35-44 mph with load over 40,000 lb: Severe."

    return {
        "level": level,
        "label": RISK_LABELS[level],
        "color": RISK_COLORS[level],
        "wind_level": wind,
        "rain_level": rain,
        "snow_level": snow,
        "load_note": load_note,
    }


def summarize_route(checkpoints: list[dict], duration_seconds: float) -> dict:
    """Mile-weighted summary. Each checkpoint carries segment_miles, the
    distance it represents (to the next checkpoint, or the final partial
    segment for the last checkpoint)."""
    miles_by_level = [0.0] * 5
    weighted = 0.0
    total = 0.0
    for cp in checkpoints:
        seg = cp["segment_miles"]
        miles_by_level[cp["risk"]["level"]] += seg
        weighted += seg * cp["risk"]["level"]
        total += seg
    avg_risk = weighted / total if total > 0 else 0.0
    worst = max((cp["risk"]["level"] for cp in checkpoints), default=0)
    return {
        "miles_by_level": [round(m, 1) for m in miles_by_level],
        "severe_miles": round(miles_by_level[3], 1),
        "high_miles": round(miles_by_level[2], 1),
        "no_travel_miles": round(miles_by_level[4], 1),
        "avg_risk": round(avg_risk, 3),
        "worst_level": worst,
        "worst_label": RISK_LABELS[worst],
        "duration_seconds": duration_seconds,
    }


def recommendation_key(summary: dict) -> tuple:
    """Sort key, best route first.

    Assessment order: fewest Severe miles, fewest High miles, lowest
    average risk, shortest travel time. No Travel miles are placed first
    because a No Travel segment is worse than a Severe one, so a route
    with any No Travel miles should never beat a route without them.
    """
    return (
        summary["no_travel_miles"],
        summary["severe_miles"],
        summary["high_miles"],
        summary["avg_risk"],
        summary["duration_seconds"],
    )


def recommend(summaries: list[dict]) -> int:
    """Index of the recommended route."""
    return min(range(len(summaries)), key=lambda i: recommendation_key(summaries[i]))
