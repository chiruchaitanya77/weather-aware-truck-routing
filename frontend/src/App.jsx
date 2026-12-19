import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet.heat";

const RISK_LABELS = ["Low", "Moderate", "High", "Severe", "No Travel"];
const RISK_COLORS = ["#22c55e", "#eab308", "#f97316", "#ef4444", "#7c3aed"];
const ROUTE_COLORS = ["#2563eb", "#db2777", "#0891b2"];
const HEAT_INTENSITY = [0.25, 0.45, 0.65, 0.85, 1.0];

function defaultDeparture() {
  const d = new Date(Date.now() + 2 * 60 * 60 * 1000);
  d.setMinutes(0, 0, 0);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function fmtDuration(seconds) {
  const h = Math.floor(seconds / 3600);
  const m = Math.round((seconds % 3600) / 60);
  return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

function fmtTime(iso) {
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export default function App() {
  const [form, setForm] = useState({
    origin: "Dallas, TX",
    destination: "Houston, TX",
    departure: defaultDeparture(),
    load_lb: 35000,
    sample_interval_miles: 25,
  });
  const [result, setResult] = useState(null);
  const [selected, setSelected] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [sliderHour, setSliderHour] = useState(0);
  const [sliderMode, setSliderMode] = useState(false);
  const [showHeat, setShowHeat] = useState(true);

  const mapRef = useRef(null);
  const mapElRef = useRef(null);
  const layerRef = useRef(null);
  const heatRef = useRef(null);

  useEffect(() => {
    if (!mapRef.current) {
      mapRef.current = L.map(mapElRef.current).setView([32.5, -96.5], 6);
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "© OpenStreetMap contributors",
        maxZoom: 18,
      }).addTo(mapRef.current);
      layerRef.current = L.layerGroup().addTo(mapRef.current);
    }
  }, []);

  const heatPoints = useMemo(() => {
    if (!result) return [];
    return result.heatmap.map((p) => [p.lat, p.lon, HEAT_INTENSITY[p.hourly_risk[sliderHour]]]);
  }, [result, sliderHour]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !result) return;
    layerRef.current.clearLayers();

    const bounds = [];
    result.routes.forEach((route, i) => {
      const isSelected = i === selected;
      const line = L.polyline(route.geometry, {
        color: ROUTE_COLORS[i % ROUTE_COLORS.length],
        weight: route.recommended ? 7 : isSelected ? 6 : 4,
        opacity: isSelected || route.recommended ? 0.95 : 0.55,
      }).addTo(layerRef.current);
      line.bindTooltip(
        `Route ${i + 1}${route.recommended ? " (Recommended)" : ""}: ${route.distance_miles} mi, ${fmtDuration(route.duration_seconds)}`
      );
      line.on("click", () => setSelected(i));
      bounds.push(...route.geometry);

      if (isSelected) {
        route.checkpoints.forEach((cp) => {
          const level = sliderMode ? cp.hourly_risk[sliderHour] : cp.risk.level;
          const marker = L.circleMarker([cp.lat, cp.lon], {
            radius: 7,
            color: "#111827",
            weight: 1.5,
            fillColor: RISK_COLORS[level],
            fillOpacity: 0.95,
          }).addTo(layerRef.current);
          marker.bindPopup(
            `<b>Mile ${cp.mile_marker}</b><br/>ETA: ${fmtTime(cp.eta)}<br/>` +
              `Risk at ETA: <b>${cp.risk.label}</b><br/>` +
              `Wind: ${cp.wind_mph} mph<br/>Rain: ${cp.rain_in_hr} in/hr<br/>Snow: ${cp.snow_in_hr} in/hr` +
              (cp.risk.load_note ? `<br/><i>${cp.risk.load_note}</i>` : "") +
              (sliderMode
                ? `<br/>Risk at +${sliderHour}h: <b>${RISK_LABELS[cp.hourly_risk[sliderHour]]}</b>`
                : "")
          );
        });
      }
    });

    const start = result.routes[0].geometry[0];
    const end = result.routes[0].geometry[result.routes[0].geometry.length - 1];
    L.marker(start).addTo(layerRef.current).bindPopup(`Origin: ${result.origin.name}`);
    L.marker(end).addTo(layerRef.current).bindPopup(`Destination: ${result.destination.name}`);

    if (bounds.length) map.fitBounds(bounds, { padding: [30, 30] });
  }, [result, selected, sliderHour, sliderMode]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (heatRef.current) {
      map.removeLayer(heatRef.current);
      heatRef.current = null;
    }
    if (showHeat && heatPoints.length) {
      heatRef.current = L.heatLayer(heatPoints, {
        radius: 38,
        blur: 28,
        maxZoom: 10,
        minOpacity: 0.35,
        gradient: { 0.25: "#22c55e", 0.45: "#eab308", 0.65: "#f97316", 0.85: "#ef4444", 1.0: "#7c3aed" },
      }).addTo(map);
    }
  }, [heatPoints, showHeat]);

  async function submit(e) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const apiBase = import.meta.env.VITE_API_BASE || "";
      const resp = await fetch(`${apiBase}/api/plan/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          origin: form.origin,
          destination: form.destination,
          departure: new Date(form.departure).toISOString(),
          load_lb: Number(form.load_lb),
          sample_interval_miles: Number(form.sample_interval_miles),
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.error || `Request failed (${resp.status}). Is the Django backend running on port 8000?`);
      setResult(data);
      setSelected(data.recommended_index);
      setSliderHour(0);
      setSliderMode(false);
    } catch (err) {
      setError(err.message);
      setResult(null);
    } finally {
      setLoading(false);
    }
  }

  const sliderTime = result
    ? new Date(new Date(result.departure).getTime() + sliderHour * 3600 * 1000)
    : null;

  return (
    <div className="layout">
      <header>
        <h1>Weather-Aware Truck Routing</h1>
        <p>Compare 3 routes by weather risk, load weight, and travel time.</p>
      </header>

      <form className="panel form" onSubmit={submit}>
        <label>
          Origin
          <input value={form.origin} onChange={(e) => setForm({ ...form, origin: e.target.value })} placeholder="Dallas, TX" required />
        </label>
        <label>
          Destination
          <input value={form.destination} onChange={(e) => setForm({ ...form, destination: e.target.value })} placeholder="Houston, TX" required />
        </label>
        <label>
          Departure date and time
          <input type="datetime-local" value={form.departure} onChange={(e) => setForm({ ...form, departure: e.target.value })} required />
        </label>
        <label>
          Load weight (lb)
          <input type="number" min="0" max="200000" step="500" value={form.load_lb} onChange={(e) => setForm({ ...form, load_lb: e.target.value })} required />
        </label>
        <label>
          Weather check every
          <select value={form.sample_interval_miles} onChange={(e) => setForm({ ...form, sample_interval_miles: e.target.value })}>
            <option value={10}>10 miles</option>
            <option value={25}>25 miles</option>
            <option value={50}>50 miles</option>
          </select>
        </label>
        <button type="submit" disabled={loading}>
          {loading ? "Planning routes..." : "Plan safest route"}
        </button>
        <div className="examples">
          Try:
          {[
            ["Chicago, IL", "Minneapolis, MN"],
            ["Denver, CO", "Salt Lake City, UT"],
            ["Atlanta, GA", "Charlotte, NC"],
          ].map(([o, d]) => (
            <button type="button" key={o} onClick={() => setForm({ ...form, origin: o, destination: d })}>
              {o} to {d}
            </button>
          ))}
        </div>
      </form>

      {error && <div className="error" role="alert">{error}</div>}

      <div className="main">
        <section className="map-wrap">
          <div ref={mapElRef} className="map" />
          <div className="legend">
            {RISK_LABELS.map((label, i) => (
              <span key={label}><i style={{ background: RISK_COLORS[i] }} />{label}</span>
            ))}
          </div>
          {result && (
            <div className="slider-box">
              <div className="slider-head">
                <strong>Forecast heatmap: +{sliderHour}h</strong>
                <span>{sliderTime.toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "numeric" })}</span>
                <label className="heat-toggle">
                  <input type="checkbox" checked={showHeat} onChange={(e) => setShowHeat(e.target.checked)} /> Heatmap
                </label>
              </div>
              <input
                type="range"
                min="0"
                max="48"
                step="1"
                value={sliderHour}
                onChange={(e) => {
                  setSliderHour(Number(e.target.value));
                  setSliderMode(true);
                }}
                aria-label="Forecast hour offset, 0 to 48 hours"
              />
              <div className="slider-scale"><span>Departure</span><span>+24h</span><span>+48h</span></div>
              <p className="hint">
                {sliderMode
                  ? "Checkpoint colors now show forecast risk at the slider time. "
                  : "Checkpoint colors show risk at each checkpoint ETA. Move the slider to preview later hours. "}
                {sliderMode && (
                  <button type="button" className="link" onClick={() => setSliderMode(false)}>
                    Back to ETA risk
                  </button>
                )}
              </p>
            </div>
          )}
        </section>

        <section className="results">
          {!result && !error && (
            <div className="panel empty">
              <h2>How it works</h2>
              <ol>
                <li>Enter origin, destination, departure time, and load weight.</li>
                <li>The app builds 3 route options and checks weather at checkpoints along each route, timed to the truck ETA at each checkpoint.</li>
                <li>Risk uses the wind, rain, snow, and load rules from the assessment.</li>
                <li>The recommended route has the fewest Severe miles, then fewest High miles, lowest average risk, and shortest time.</li>
              </ol>
            </div>
          )}

          {result && (
            <>
              <h2>
                {result.origin.name} to {result.destination.name}
              </h2>
              <p className="sub">
                Departing {fmtTime(result.departure)} with {Number(result.load_lb).toLocaleString()} lb.
                Weather sampled every {result.requested_interval_miles} miles at checkpoint ETAs.
              </p>
              {result.routes.length < 3 && (
                <p className="warn">Only {result.routes.length} distinct route(s) could be generated for this trip.</p>
              )}
              <div className="cards">
                {result.routes.map((route, i) => (
                  <article
                    key={i}
                    className={`card ${i === selected ? "selected" : ""}`}
                    onClick={() => setSelected(i)}
                    style={{ borderTopColor: ROUTE_COLORS[i % ROUTE_COLORS.length] }}
                  >
                    <h3>
                      Route {i + 1}
                      {route.recommended && <span className="badge">Recommended</span>}
                    </h3>
                    <p className="source">{route.source}</p>
                    <dl>
                      <div><dt>Distance</dt><dd>{route.distance_miles} mi</dd></div>
                      <div><dt>Drive time</dt><dd>{fmtDuration(route.duration_seconds)}</dd></div>
                      <div><dt>Arrival</dt><dd>{fmtTime(route.arrival)}</dd></div>
                      <div><dt>Worst risk</dt><dd style={{ color: RISK_COLORS[route.summary.worst_level] }}>{route.summary.worst_label}</dd></div>
                      <div><dt>Severe miles</dt><dd>{route.summary.severe_miles}</dd></div>
                      <div><dt>High miles</dt><dd>{route.summary.high_miles}</dd></div>
                      <div><dt>No Travel miles</dt><dd>{route.summary.no_travel_miles}</dd></div>
                      <div><dt>Avg risk score</dt><dd>{route.summary.avg_risk}</dd></div>
                    </dl>
                    <div className="risk-bar" title="Miles by risk level">
                      {route.summary.miles_by_level.map((miles, level) =>
                        miles > 0 ? (
                          <span
                            key={level}
                            style={{ background: RISK_COLORS[level], width: `${(miles / route.distance_miles) * 100}%` }}
                            title={`${RISK_LABELS[level]}: ${miles} mi`}
                          />
                        ) : null
                      )}
                    </div>
                  </article>
                ))}
              </div>

              <h3>Checkpoints on Route {selected + 1}</h3>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr><th>Mile</th><th>ETA</th><th>Wind</th><th>Rain</th><th>Snow</th><th>Risk at ETA</th></tr>
                  </thead>
                  <tbody>
                    {result.routes[selected].checkpoints.map((cp, i) => (
                      <tr key={i}>
                        <td>{cp.mile_marker}</td>
                        <td>{fmtTime(cp.eta)}</td>
                        <td>{cp.wind_mph} mph</td>
                        <td>{cp.rain_in_hr} in/hr</td>
                        <td>{cp.snow_in_hr} in/hr</td>
                        <td>
                          <span className="pill" style={{ background: RISK_COLORS[cp.risk.level] }}>
                            {cp.risk.label}
                          </span>
                          {cp.risk.load_note && <div className="load-note">{cp.risk.load_note}</div>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>
      </div>

      <footer>
        Routing by OSRM, weather and geocoding by Open-Meteo, map tiles by OpenStreetMap. Forecast data only, not for real dispatch decisions.
      </footer>
    </div>
  );
}
