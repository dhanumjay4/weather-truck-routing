# Loom Walkthrough Script (5–10 minutes)

Target length: ~8 minutes. Prepare beforehand: backend running on `localhost:8000` with a valid `ORS_API_KEY`,
frontend running on `localhost:5173`, and a second trip with heavy load ready for the load-rule demo.

---

## 0:00 – 0:30 | Intro

> "This is WeatherRoute, a weather-aware truck routing dashboard. It plans three alternative routes between an origin
> and destination, pulls hourly weather forecasts for checkpoints along each route at the truck's estimated arrival
> time, scores wind, rain, snow and load-based risk, and recommends the safest route using a strict lexicographic
> priority."

Show the repository layout briefly: `backend/` (Django + services), `frontend/` (React + Vite).

## 0:30 – 1:30 | Architecture in one slide

- Frontend: React + Vite + Tailwind, React Leaflet, Recharts.
- Backend: Django REST Framework; five endpoints: `/routes/generate/`, `/weather/checkpoints/`, `/risk/analyze/`,
  `/routes/recommend/`, `/forecast/`.
- Services are separated: ORS client, Open-Meteo client, risk engine, route analyzer.
- External APIs: OpenRouteService for geocoding and routes; Open-Meteo for hourly forecasts; OpenStreetMap for tiles.
- API keys live only in `backend/.env` — never in frontend code.

## 1:30 – 2:30 | Planning a trip

1. In the left panel, enter Origin `Chicago, IL` and Destination `Denver, CO` (or any pair you have prepared).
2. Departure date/time: keep the prefilled time (1 hour from now).
3. Truck load weight: `42000`.
4. Select checkpoint interval `25 miles` (mention options 10 / 25 / 50).
5. Click **Analyze routes**.

While loading, explain the four sequential API calls: generate routes → attach weather series → analyze risk →
recommend.

## 2:30 – 4:00 | Map and route options

- Three colored routes appear (blue, purple, teal) with direction arrows showing distance and duration labels.
- Origin marker A and destination marker B.
- Click a route line or a card in **Route options** to focus it: checkpoints appear for the active route.
- Click a checkpoint marker: popup shows checkpoint number, distance from origin, estimated arrival time, wind speed,
  rain intensity, snow intensity, forecast valid time, final risk classification and the driving factor ("Driven by").
- Point out the map legend (risk colors low → no travel) and the translucent heatmap circles along the selected route.
  Larger/redder circles = more dangerous weather sections.

## 4:00 – 5:00 | Recommendation panel

- The green panel names the recommended route and explains **why** in words: e.g. "avoided No Travel conditions",
  "fewer severe-risk miles than Route 2", "shorter estimated travel time".
- Show the comparison table: rank, severe miles, high miles, average risk, travel time, distance, status.
- Explain the priority order: no-travel guard → fewest severe miles → fewest high miles → lowest average risk → shortest
  time. No weighted score.

## 5:00 – 6:00 | Forecast timeline slider

- Drag the slider from 0 to 48 hours. Show that the selected reference time, risk badges on the map, heatmap circles,
  recommendation panel, comparison cards, charts and checkpoint table all update together.
- Point out the availability strip: indigo = forecast available for all checkpoints, amber = partial, grey = no
  forecast data. "We never invent weather values — unavailable hours are shown as unavailable."
- Mention that the slider re-evaluates the server's hourly series locally with the same thresholds (mirrored in
  `frontend/src/utils/riskEngine.js`), so it is instant and makes no duplicate API calls.

## 6:00 – 7:00 | Charts and checkpoint table

- **Risk distribution by distance** (stacked bars in miles per risk level for the three routes).
- **Travel time & distance comparison** (dual axis).
- **Weather checkpoints table** for the active route: distance, ETA, wind, rain, snow, risk badge, drivers.

## 7:00 – 8:00 | Load rules and tests

- Change truck load to `46000` lb and re-run the same trip with a route that had wind in the 45–54 mph band: explain the
  rule "wind 45–54 mph + load > 30,000 lb → No Travel" and that the route gets an **Unsafe** badge and cannot be
  recommended over a route without No Travel conditions.
- Show the risk table: wind ≥ 55 → No Travel for all loads; wind 35–44 + load > 40,000 → Severe.
- Run backend tests on screen:
  ```bash
  cd backend
  python manage.py test routing -v 2
  ```
  Mention what is covered: exact thresholds and boundary values, load rules, arrival-time weather mapping, slider offset
  indexing, unavailable-forecast handling, distance-weighted risk miles, lexicographic ranking, No-Travel guard, API
  validation and 502 upstream errors.

## 8:00 – 8:30 | Wrap-up

- Mention fallbacks and limitations: ORS may return fewer than 3 alternatives → real detour routes via ORS waypoints;
  `driving-hgv` falls back to `driving-car` when rejected; forecasts cover ~16 days and unavailable hours are flagged;
  weather responses cached 15 minutes; API keys only server-side.
- Close: "Deployment instructions are in `docs/DEPLOYMENT.md`."
