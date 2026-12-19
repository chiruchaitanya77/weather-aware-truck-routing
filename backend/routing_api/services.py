"""Orchestration: geocode, route, sample, weather, risk, recommend, heatmap."""
from datetime import datetime, timedelta, timezone

from . import clients
from .geo import bearing_deg, meters_to_miles, offset_point, sample_checkpoints
from .risk import classify, recommend, summarize_route

MAX_CHECKPOINTS_PER_ROUTE = 80
HEATMAP_HOURS = 49  # 0..48 inclusive


def _route_signature(route: dict) -> tuple:
    coords = route["geometry"]["coordinates"]
    mid = coords[len(coords) // 2]
    return (round(meters_to_miles(route["distance"]) / 5), round(mid[0], 1), round(mid[1], 1))


def get_three_routes(origin: dict, destination: dict) -> list[dict]:
    """Ask OSRM for alternatives. The public OSRM server often returns
    only 1-2 routes, so if fewer than 3 come back we request extra
    options through offset via-points near the corridor midpoint and
    keep the distinct ones. Each returned route is tagged with how it
    was produced so the UI can label it honestly."""
    start = (origin["lat"], origin["lon"])
    end = (destination["lat"], destination["lon"])
    routes = []
    seen = set()

    def add(route, source):
        sig = _route_signature(route)
        if sig in seen:
            return False
        seen.add(sig)
        routes.append({**route, "_source": source})
        return True

    for route in clients.osrm_routes([start, end], alternatives=3):
        add(route, "OSRM alternative")

    if len(routes) < 3:
        mid_lat = (start[0] + end[0]) / 2
        mid_lon = (start[1] + end[1]) / 2
        heading = bearing_deg(start[0], start[1], end[0], end[1])
        trip_miles = max(meters_to_miles(routes[0]["distance"]), 50)
        # Try perpendicular offsets on both sides, growing if needed.
        for frac in (0.08, 0.15, 0.25):
            for side in (90, -90):
                if len(routes) >= 3:
                    break
                via = offset_point(mid_lat, mid_lon, heading + side, trip_miles * frac)
                try:
                    detour = clients.osrm_routes([start, via, end])[0]
                except clients.UpstreamError:
                    continue
                # Skip absurd detours (more than 60% longer than the best).
                if detour["distance"] > routes[0]["distance"] * 1.6:
                    continue
                add(detour, "Via-point alternative")
            if len(routes) >= 3:
                break

    routes.sort(key=lambda r: r["duration"])
    return routes[:3]


def _hour_index(times: list[str], when: datetime) -> int:
    """Index of the forecast hour nearest to `when` (UTC)."""
    target = when.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    if when.minute >= 30:
        target += timedelta(hours=1)
    key = target.strftime("%Y-%m-%dT%H:%M")
    try:
        return times.index(key)
    except ValueError:
        # Clamp to the available window.
        if not times or key < times[0]:
            return 0
        return len(times) - 1


def _weather_at(forecast: dict, idx: int, load_lb: float) -> dict:
    def val(series):
        v = series[idx] if idx < len(series) else None
        return float(v) if v is not None else 0.0

    wind, rain, snow = val(forecast["wind_mph"]), val(forecast["rain_in_hr"]), val(forecast["snow_in_hr"])
    return {
        "wind_mph": round(wind, 1),
        "rain_in_hr": round(rain, 3),
        "snow_in_hr": round(snow, 3),
        "risk": classify(wind, rain, snow, load_lb),
    }


def _hourly_risk_levels(forecast: dict, departure: datetime, load_lb: float) -> list[int]:
    """Risk level for each hour offset 0..48 from departure (slider data)."""
    base = _hour_index(forecast["times"], departure.replace(minute=0, second=0, microsecond=0))
    levels = []
    for offset in range(HEATMAP_HOURS):
        idx = min(base + offset, len(forecast["times"]) - 1)
        levels.append(_weather_at(forecast, idx, load_lb)["risk"]["level"])
    return levels


def plan_trip(origin_text, destination_text, departure: datetime, load_lb: float, interval_miles: float) -> dict:
    origin = clients.geocode(origin_text)
    destination = clients.geocode(destination_text)
    raw_routes = get_three_routes(origin, destination)

    # Sample checkpoints per route, widening the interval if a very long
    # trip would produce too many weather lookups.
    sampled = []
    for route in raw_routes:
        coords = route["geometry"]["coordinates"]
        interval = interval_miles
        checkpoints, total_miles = sample_checkpoints(coords, route["duration"], departure, interval)
        while len(checkpoints) > MAX_CHECKPOINTS_PER_ROUTE:
            interval *= 2
            checkpoints, total_miles = sample_checkpoints(coords, route["duration"], departure, interval)
        sampled.append((route, checkpoints, total_miles, interval))

    # Heatmap corridor points: sample each route every ~25 miles plus
    # points offset 15 miles to each side, so the heat layer covers a
    # corridor rather than a thin line.
    heat_points = []
    for route, _cps, _total, _interval in sampled:
        coords = route["geometry"]["coordinates"]
        corridor, _ = sample_checkpoints(coords, route["duration"], departure, 25)
        for i, cp in enumerate(corridor):
            heat_points.append((cp["lat"], cp["lon"]))
            if 0 < i < len(corridor) - 1:
                nxt = corridor[i + 1]
                heading = bearing_deg(cp["lat"], cp["lon"], nxt["lat"], nxt["lon"])
                heat_points.append(offset_point(cp["lat"], cp["lon"], heading + 90, 15))
                heat_points.append(offset_point(cp["lat"], cp["lon"], heading - 90, 15))
    # Dedupe nearby heat points to keep the weather request small.
    deduped, seen_keys = [], set()
    for lat, lon in heat_points:
        key = (round(lat, 1), round(lon, 1))
        if key not in seen_keys:
            seen_keys.add(key)
            deduped.append((round(lat, 5), round(lon, 5)))
    heat_points = deduped[:220]

    # One batched weather fetch for every checkpoint and heat point.
    checkpoint_points = [(cp["lat"], cp["lon"]) for _r, cps, _t, _i in sampled for cp in cps]
    start_date = departure.astimezone(timezone.utc).date().isoformat()
    end_date = (departure.astimezone(timezone.utc) + timedelta(days=4)).date().isoformat()
    forecasts = clients.weather_hourly(checkpoint_points + heat_points, start_date, end_date)
    cp_forecasts = forecasts[: len(checkpoint_points)]
    heat_forecasts = forecasts[len(checkpoint_points) :]

    routes_out = []
    cursor = 0
    for route, checkpoints, total_miles, interval in sampled:
        enriched = []
        for cp in checkpoints:
            forecast = cp_forecasts[cursor]
            cursor += 1
            weather = _weather_at(forecast, _hour_index(forecast["times"], cp["eta"]), load_lb)
            enriched.append(
                {
                    "mile_marker": cp["mile_marker"],
                    "lat": cp["lat"],
                    "lon": cp["lon"],
                    "eta": cp["eta"].isoformat(),
                    "segment_miles": cp["segment_miles"],
                    "wind_mph": weather["wind_mph"],
                    "rain_in_hr": weather["rain_in_hr"],
                    "snow_in_hr": weather["snow_in_hr"],
                    "risk": weather["risk"],
                    "hourly_risk": _hourly_risk_levels(forecast, departure, load_lb),
                }
            )
        summary = summarize_route(enriched, route["duration"])
        routes_out.append(
            {
                "source": route["_source"],
                "distance_miles": round(meters_to_miles(route["distance"]), 1),
                "duration_seconds": route["duration"],
                "arrival": (departure + timedelta(seconds=route["duration"])).isoformat(),
                "sample_interval_miles": interval,
                "geometry": [[lat, lon] for lon, lat in route["geometry"]["coordinates"]],
                "checkpoints": enriched,
                "summary": summary,
            }
        )

    recommended = recommend([r["summary"] for r in routes_out])
    for i, route in enumerate(routes_out):
        route["recommended"] = i == recommended

    heatmap = [
        {"lat": lat, "lon": lon, "hourly_risk": _hourly_risk_levels(fc, departure, load_lb)}
        for (lat, lon), fc in zip(heat_points, heat_forecasts)
    ]

    return {
        "origin": origin,
        "destination": destination,
        "departure": departure.isoformat(),
        "load_lb": load_lb,
        "requested_interval_miles": interval_miles,
        "routes": routes_out,
        "recommended_index": recommended,
        "heatmap": heatmap,
        "heatmap_hours": HEATMAP_HOURS,
    }
