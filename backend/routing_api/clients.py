"""Third-party API clients. All free, no API key required.

- Geocoding: Open-Meteo Geocoding API
- Routing:   OSRM public demo server (router.project-osrm.org)
- Weather:   Open-Meteo Forecast API (hourly wind, rain, snowfall)

Only the Python standard library is used for HTTP so the backend has a
single dependency (Django).
"""
import json
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "spotter-weather-routing-assessment/1.0"
TIMEOUT = 20


class UpstreamError(Exception):
    """Raised when a third-party API fails or returns unusable data."""


def _get_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise UpstreamError(f"Upstream API returned HTTP {exc.code}.") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise UpstreamError(f"Could not reach upstream API: {exc}") from exc


def geocode(place: str) -> dict:
    """Resolve a place name like 'Dallas, TX' to coordinates."""
    query = place.strip()
    params = urllib.parse.urlencode(
        {"name": query.split(",")[0].strip(), "count": 5, "language": "en", "format": "json"}
    )
    data = _get_json(f"https://geocoding-api.open-meteo.com/v1/search?{params}")
    results = data.get("results") or []
    if not results:
        raise UpstreamError(f"Could not find a place matching '{place}'. Try 'City, ST'.")
    # If the user typed a state code, prefer a result in that state.
    chosen = results[0]
    if "," in query:
        hint = query.split(",")[-1].strip().lower()
        for r in results:
            admin = (r.get("admin1") or "").lower()
            if hint and (hint == admin or admin.startswith(hint)):
                chosen = r
                break
    label = chosen["name"]
    if chosen.get("admin1"):
        label += f", {chosen['admin1']}"
    if chosen.get("country_code") and chosen["country_code"] != "US":
        label += f", {chosen['country']}"
    return {"name": label, "lat": chosen["latitude"], "lon": chosen["longitude"]}


def osrm_routes(points: list[tuple[float, float]], alternatives: int = 0) -> list[dict]:
    """points are (lat, lon). Returns raw OSRM route dicts."""
    coords = ";".join(f"{lon},{lat}" for lat, lon in points)
    params = urllib.parse.urlencode(
        {
            "alternatives": alternatives if alternatives else "false",
            "overview": "full",
            "geometries": "geojson",
        }
    )
    data = _get_json(f"https://router.project-osrm.org/route/v1/driving/{coords}?{params}")
    if data.get("code") != "Ok" or not data.get("routes"):
        raise UpstreamError("Routing service could not find a drivable route between those places.")
    return data["routes"]


def weather_hourly(points: list[tuple[float, float]], start_date: str, end_date: str) -> list[dict]:
    """Hourly forecast for many points in batched multi-location requests.

    Returns one dict per point: {"times": [...], "wind_mph": [...],
    "rain_in_hr": [...], "snow_in_hr": [...]} with UTC ISO hour strings.
    Open-Meteo returns rain and snowfall already converted when
    precipitation_unit=inch, and wind in mph with wind_speed_unit=mph.
    """
    out: list[dict] = []
    chunk_size = 50
    for i in range(0, len(points), chunk_size):
        chunk = points[i : i + chunk_size]
        params = urllib.parse.urlencode(
            {
                "latitude": ",".join(str(p[0]) for p in chunk),
                "longitude": ",".join(str(p[1]) for p in chunk),
                "hourly": "wind_speed_10m,rain,snowfall",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "timezone": "UTC",
                "start_date": start_date,
                "end_date": end_date,
            }
        )
        data = _get_json(f"https://api.open-meteo.com/v1/forecast?{params}")
        locations = data if isinstance(data, list) else [data]
        if len(locations) != len(chunk):
            raise UpstreamError("Weather service returned an unexpected number of locations.")
        for loc in locations:
            hourly = loc.get("hourly") or {}
            out.append(
                {
                    "times": hourly.get("time") or [],
                    "wind_mph": hourly.get("wind_speed_10m") or [],
                    "rain_in_hr": hourly.get("rain") or [],
                    "snow_in_hr": hourly.get("snowfall") or [],
                }
            )
    return out
