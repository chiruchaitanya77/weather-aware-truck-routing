import json
from datetime import datetime, timedelta, timezone

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import services
from .clients import UpstreamError


@require_GET
def health(request):
    return JsonResponse({"status": "ok", "service": "weather-aware-truck-routing"})


@csrf_exempt
@require_POST
def plan(request):
    try:
        body = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "Request body must be JSON."}, status=400)

    origin = str(body.get("origin") or "").strip()
    destination = str(body.get("destination") or "").strip()
    if not origin or not destination:
        return JsonResponse({"error": "Origin and destination are required."}, status=400)

    try:
        load_lb = float(body.get("load_lb"))
    except (TypeError, ValueError):
        return JsonResponse({"error": "Load weight in lb is required and must be a number."}, status=400)
    if load_lb < 0 or load_lb > 200000:
        return JsonResponse({"error": "Load weight must be between 0 and 200,000 lb."}, status=400)

    interval = body.get("sample_interval_miles", 25)
    if interval not in (10, 25, 50):
        return JsonResponse({"error": "Sample interval must be 10, 25, or 50 miles."}, status=400)

    raw_departure = str(body.get("departure") or "").strip()
    try:
        departure = datetime.fromisoformat(raw_departure.replace("Z", "+00:00"))
    except ValueError:
        return JsonResponse({"error": "Departure must be an ISO date/time."}, status=400)
    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=timezone.utc)

    now = datetime.now(timezone.utc)
    if departure < now - timedelta(days=1):
        return JsonResponse(
            {"error": "Departure is in the past. Pick a time from today onward so forecast weather exists."},
            status=400,
        )
    if departure > now + timedelta(days=13):
        return JsonResponse(
            {"error": "Departure is too far ahead. Forecasts cover about 13 days."}, status=400
        )

    try:
        result = services.plan_trip(origin, destination, departure, load_lb, float(interval))
    except UpstreamError as exc:
        return JsonResponse({"error": str(exc)}, status=502)
    return JsonResponse(result)
