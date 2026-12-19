"""Geometry helpers: distances, unit conversions, checkpoint sampling.

Checkpoint ETAs assume the truck covers the route at a constant average
speed (route duration spread evenly over route distance). That keeps the
ETA interpolation simple, explainable, and testable. The limitation is
documented in the README.
"""
import math
from datetime import datetime, timedelta

METERS_PER_MILE = 1609.344
EARTH_RADIUS_MILES = 3958.7613


def meters_to_miles(meters: float) -> float:
    return meters / METERS_PER_MILE


def miles_to_meters(miles: float) -> float:
    return miles * METERS_PER_MILE


def kmh_to_mph(kmh: float) -> float:
    return kmh * 0.6213711922


def cm_to_inches(cm: float) -> float:
    return cm / 2.54


def haversine_miles(lat1, lon1, lat2, lon2) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


def cumulative_distances(coords: list[list[float]]) -> list[float]:
    """coords are [lon, lat] pairs (GeoJSON order). Returns miles from start."""
    out = [0.0]
    for i in range(1, len(coords)):
        lon1, lat1 = coords[i - 1]
        lon2, lat2 = coords[i]
        out.append(out[-1] + haversine_miles(lat1, lon1, lat2, lon2))
    return out


def interpolate_at_distance(coords, cumulative, target_miles):
    """Linear interpolation of lat/lon at a distance along the polyline."""
    if target_miles <= 0:
        lon, lat = coords[0]
        return lat, lon
    if target_miles >= cumulative[-1]:
        lon, lat = coords[-1]
        return lat, lon
    # Binary search for the segment containing target_miles.
    lo, hi = 0, len(cumulative) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if cumulative[mid] < target_miles:
            lo = mid + 1
        else:
            hi = mid
    idx = lo
    seg_start, seg_end = cumulative[idx - 1], cumulative[idx]
    frac = 0.0 if seg_end == seg_start else (target_miles - seg_start) / (seg_end - seg_start)
    lon1, lat1 = coords[idx - 1]
    lon2, lat2 = coords[idx]
    return lat1 + (lat2 - lat1) * frac, lon1 + (lon2 - lon1) * frac


def sample_checkpoints(coords, duration_seconds, departure: datetime, interval_miles: float):
    """Sample checkpoints every interval_miles along the route.

    Always includes the origin (mile 0) and the destination. Each
    checkpoint gets an ETA from constant-speed interpolation and a
    segment_miles value (distance to the next checkpoint; the last
    checkpoint represents 0 extra miles because the previous checkpoint
    already covers the final partial segment).
    """
    cumulative = cumulative_distances(coords)
    total_miles = cumulative[-1]
    if total_miles <= 0:
        raise ValueError("Route has zero length.")

    marks = []
    mile = 0.0
    while mile < total_miles:
        marks.append(mile)
        mile += interval_miles
    if marks[-1] < total_miles:
        marks.append(total_miles)

    checkpoints = []
    for i, mark in enumerate(marks):
        lat, lon = interpolate_at_distance(coords, cumulative, mark)
        frac = mark / total_miles
        eta = departure + timedelta(seconds=duration_seconds * frac)
        segment = (marks[i + 1] - mark) if i + 1 < len(marks) else 0.0
        checkpoints.append(
            {
                "mile_marker": round(mark, 1),
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "eta": eta,
                "segment_miles": round(segment, 3),
            }
        )
    return checkpoints, total_miles


def offset_point(lat, lon, bearing_deg, distance_miles):
    """Destination point from a start point, bearing, and distance."""
    delta = distance_miles / EARTH_RADIUS_MILES
    theta = math.radians(bearing_deg)
    phi1, lmb1 = math.radians(lat), math.radians(lon)
    phi2 = math.asin(
        math.sin(phi1) * math.cos(delta) + math.cos(phi1) * math.sin(delta) * math.cos(theta)
    )
    lmb2 = lmb1 + math.atan2(
        math.sin(theta) * math.sin(delta) * math.cos(phi1),
        math.cos(delta) - math.sin(phi1) * math.sin(phi2),
    )
    return math.degrees(phi2), (math.degrees(lmb2) + 540) % 360 - 180


def bearing_deg(lat1, lon1, lat2, lon2) -> float:
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dlmb = math.radians(lon2 - lon1)
    x = math.sin(dlmb) * math.cos(phi2)
    y = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlmb)
    return (math.degrees(math.atan2(x, y)) + 360) % 360
