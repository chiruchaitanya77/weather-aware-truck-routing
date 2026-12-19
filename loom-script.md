# Loom walkthrough script (5 to 10 minutes)

Simple points to speak in your own words. Do not read it word for word.
Keep the app open on the hosted link, and keep the GitHub repo open in a
second tab.

## 0:00 to 0:45 - Intro

- Hi, I am Chiru. This is my weather-aware truck routing app.
- Problem: a driver needs the safest route, not only the fastest route.
- Inputs are origin, destination, departure time, and load weight.
- Output is 3 route options with weather risk and one recommended route.

## 0:45 to 2:30 - Live demo, first trip

- Use Dallas, TX to Houston, TX. Keep load at 35,000 lb. Sampling 25 miles.
- Click "Plan safest route". Mention it calls live APIs, so it takes a few seconds.
- Show the 3 routes on the map, each with its own color.
- Point at the green "Recommended" badge on one route card.
- Read the card numbers: distance, drive time, arrival, worst risk,
  Severe miles, High miles, No Travel miles, average risk.
- Click a different route card. Map checkpoints change to that route.
- Click one checkpoint marker. Show mile, ETA, wind, rain, snow, and risk at ETA.
- Scroll the checkpoint table below the cards.

## 2:30 to 4:00 - Heatmap and 0 to 48 hour slider

- Point at the heat layer along the corridor.
- Green is Low, yellow Moderate, orange High, red Severe, purple No Travel.
- Drag the slider slowly from 0 to 48 hours. Heat colors update live.
- Explain: the backend sends hourly risk for all 49 hours in one response,
  so the slider needs no extra network calls. That keeps it smooth.
- Explain checkpoint colors: default is risk at checkpoint ETA. After
  moving the slider, colors show risk at the slider time. Click
  "Back to ETA risk" to return.
- Toggle the heatmap checkbox off and on.

## 4:00 to 5:30 - Second trip and load rules

- Try Chicago, IL to Minneapolis, MN with a heavy load, like 45,000 lb.
- Explain the load rules with simple examples:
  - Wind 55 mph or more means No Travel for any load.
  - Wind 45 to 54 mph with load over 30,000 lb means No Travel.
  - Wind 35 to 44 mph with load over 40,000 lb means Severe.
- Change the load weight and plan again. Show risk can change with load.
- Change sampling to 10 miles and plan again. More checkpoints, more detail.
- Show one error case quickly, for example a wrong city name. The app
  shows a clear error. It never shows fake weather as real data.

## 5:30 to 7:30 - How the logic works

- Geocoding and weather come from Open-Meteo. Routing comes from OSRM.
  Map is Leaflet with OpenStreetMap tiles. All free, no API keys.
- Checkpoints are sampled every 10, 25, or 50 miles along the route line.
- ETA at each checkpoint uses constant average speed interpolation.
  Simple, clear, and easy to test. This is a known limitation.
- Weather is taken at the hour nearest to each checkpoint ETA.
- Risk is the worst of wind, rain, and snow, then load rules apply.
- Each checkpoint represents the miles to the next checkpoint, so the app
  counts Severe miles and High miles, not only checkpoint counts.
- Recommendation order: fewest No Travel miles, fewest Severe miles,
  fewest High miles, lowest average risk, then shortest time.
- Honest note: OSRM often returns only 1 or 2 alternatives. So the
  backend also asks for routes through offset via-points, removes
  duplicates and very long detours, and labels each route source in the UI.

## 7:30 to 8:30 - Code and tests

- Switch to the GitHub tab. Show folder structure: frontend and backend.
- Backend is Django with small modules: risk, geo, clients, services, views.
- Risk logic is separate from API code, so it is easy to test.
- Show the tests folder. 25 unit tests cover thresholds, load rules,
  recommendation order, checkpoint sampling, ETA interpolation, and
  unit conversions.
- If time permits, run the test command in a terminal and show all pass.

## 8:30 to 9:30 - Limitations and next steps

- Constant speed ETA is a simplification. Next step is per-segment timing.
- OSRM demo server has no uptime promise and no truck restrictions.
- Weather is hourly forecast, nearest hour to ETA.
- Next steps I would add: response caching, truck profile routing,
  wind gusts, and alerts when a route turns No Travel.

## 9:30 to 10:00 - Close

- Recap in one line: 3 routes, weather at real ETAs, load-aware risk,
  clear recommendation, heatmap with 48 hour slider.
- Thank the reviewer and stop recording.

## Recording checklist

- Record after the hosted app and GitHub repo are ready, so links match.
- Test the demo trips once before recording. Pick a departure time a few
  hours ahead so forecast data exists.
- Keep the browser zoom at 100 percent and close extra tabs.
- Speak slowly. Short sentences are fine.
- Total target: 7 to 9 minutes.
