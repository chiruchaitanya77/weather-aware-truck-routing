# Weather-Aware Truck Routing

A React + Django web app that helps a truck driver choose the safest route
based on weather, load weight, and travel time. Built for the Spotter
Full Stack Developer assessment.

The user enters origin, destination, departure date/time, and load weight.
The app generates 3 route options, samples forecast weather at checkpoints
along each route using the truck ETA at each checkpoint, classifies risk
with the assessment rules, recommends the best route, and shows everything
on a map with a weather heatmap and a 0 to 48 hour forecast slider.

## How to run locally

You need Python 3.10+ and Node 18+. No API keys are required.

Backend (terminal 1):

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver 127.0.0.1:8000
```

Frontend (terminal 2):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 and click "Plan safest route". The Vite dev
server proxies `/api` calls to Django on port 8000.

Run the backend tests:

```bash
cd backend
.venv/bin/python manage.py test
```

## Architecture

```
frontend/   React + Vite single page app
  src/App.jsx       Form, Leaflet map, route cards, checkpoint table,
                    heatmap layer, 0-48h slider
backend/    Django JSON API (no database use beyond Django defaults)
  routing_api/
    risk.py       Risk thresholds, load rules, route summary, recommendation
    geo.py        Haversine distance, unit conversions, checkpoint
                  sampling, ETA interpolation
    clients.py    Open-Meteo geocoding + forecast, OSRM routing clients
    services.py   Orchestration: geocode, route, sample, weather, risk,
                  recommendation, heatmap corridor points
    views.py      POST /api/plan/, GET /api/health/
    tests/        Unit tests for risk, load rules, recommendation,
                  sampling, ETA interpolation, conversions
```

Request flow for `POST /api/plan/`:

1. Geocode origin and destination with Open-Meteo.
2. Ask OSRM for up to 3 route alternatives.
3. Sample checkpoints every 10, 25, or 50 miles along each route polyline
   and compute each checkpoint ETA by constant-speed interpolation
   (route duration spread evenly over route distance).
4. Build heatmap corridor points: each route sampled every 25 miles plus
   points offset 15 miles to each side.
5. Fetch hourly forecast weather for all checkpoints and corridor points
   in batched multi-location Open-Meteo requests.
6. Classify risk at each checkpoint using weather at its ETA hour, and
   also store hourly risk levels for hours 0 to 48 from departure so the
   frontend slider updates instantly with no extra network calls.
7. Summarize each route (miles by risk level, average risk, worst risk)
   and pick the recommended route.

## API choices

All third-party APIs are free and need no key:

- Routing: OSRM public server (`router.project-osrm.org`) with
  `alternatives=3` and full GeoJSON geometry.
- Geocoding: Open-Meteo Geocoding API.
- Weather: Open-Meteo Forecast API, hourly `wind_speed_10m`, `rain`, and
  `snowfall`, requested directly in mph and inches
  (`wind_speed_unit=mph`, `precipitation_unit=inch`) so values compare
  against the assessment thresholds with no conversion error.
- Map: Leaflet with OpenStreetMap tiles and the leaflet.heat plugin.

One real limitation found while building: the public OSRM server often
returns only 1 or 2 alternatives (for example Dallas to Houston returns
1). To still offer 3 options, the backend requests extra routes through
via-points offset perpendicular to the corridor midpoint, rejects detours
more than 60% longer than the best route, removes duplicates, and labels
each route in the UI as "OSRM alternative" or "Via-point alternative" so
the source of every option is honest.

## Risk rules implemented

Levels: Low, Moderate, High, Severe, No Travel. Overall checkpoint risk is
the worst of wind, rain, and snow, then load rules are applied.

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind | <25 mph | 25-34 | 35-44 | 45-54 | >=55 mph |
| Rain | <0.10 in/hr | 0.10-0.25 | 0.25-0.50 | 0.50-1.00 | >1.00 |
| Snow | <0.5 in/hr | 0.5-1.0 | 1.0-2.0 | 2.0-3.0 | >3.0 |

Boundary handling: lower bound inclusive, upper bound exclusive, except
rain at exactly 1.00 in/hr and snow at exactly 3.0 in/hr stay Severe
because No Travel starts strictly above those values.

Load rules:

- Wind >=55 mph: No Travel for any load.
- Wind 45-54 mph and load over 30,000 lb: No Travel.
- Wind 35-44 mph and load over 40,000 lb: Severe.
- Exactly 30,000 lb or 40,000 lb does not trigger the rule (the spec says
  "over").

Route recommendation order: fewest No Travel miles first (a No Travel
segment is worse than Severe, so it should never win), then fewest Severe
miles, fewest High miles, lowest mile-weighted average risk, and shortest
travel time, as specified.

Miles by risk level: each checkpoint represents the segment to the next
checkpoint, so risk miles add up across the route instead of counting
checkpoints.

## Heatmap and slider

The backend returns, for every corridor point and checkpoint, the risk
level for each hour from departure (hour 0) to departure + 48 hours. The
slider re-renders the heat layer and checkpoint colors from that data
locally, which keeps sliding smooth with zero extra requests. By default
checkpoint colors show risk at the checkpoint ETA. Moving the slider
switches checkpoint colors to forecast risk at the slider time, and a
"Back to ETA risk" button returns to the default view. The popup always
shows both values so there is no confusion.

## Error handling

- Missing or invalid inputs return a clear 400 message shown in the UI.
- Unknown place names, no drivable route, and upstream API failures
  return a clear error. No fake or demo weather data is ever shown as if
  it were real.
- Departure times in the past or more than about 13 days ahead are
  rejected because forecast data does not cover them.

## Limitations and tradeoffs

- ETA interpolation assumes constant average speed. Real truck speed
  varies with terrain, traffic, and rest stops. Per-segment durations
  from OSRM steps would improve this.
- OSRM public server is a demo service with no uptime guarantee and car
  routing profile, not truck restrictions (height, weight, hazmat).
- Weather is hourly forecast at the nearest hour to each ETA, at 10 m
  wind. Gusts are not part of the spec and are not used.
- Very long trips widen the sampling interval automatically (doubling)
  to cap weather lookups at 80 checkpoints per route. The effective
  interval is returned in the API response.
- A typical plan request takes about 5 to 10 seconds because it waits on
  geocoding, routing, and batched weather calls. Caching geocoding and
  weather responses would speed up repeat trips.

## Deploying (for the hosted deliverable)

- Backend: any Python host (Render, Railway, Fly.io). Start command:
  `gunicorn config.wsgi --chdir backend --bind 0.0.0.0:$PORT`. Set
  `DJANGO_DEBUG=0`, a real `DJANGO_SECRET_KEY`, and
  `DJANGO_ALLOWED_HOSTS` to your domain.
- Frontend: build with `npm run build` after setting
  `VITE_API_BASE=https://your-backend-domain`, then host `frontend/dist`
  on Vercel, Netlify, or similar.

## AI assistance disclosure

I used an AI coding assistant while building this project to help scaffold
the app, implement the risk and sampling logic, and write tests and
documentation. I reviewed the code, ran the tests, and verified the app
against live routing and weather APIs before submitting.
