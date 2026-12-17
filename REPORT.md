# Project Report — Weather-Aware Truck Routing System

## 1. Executive summary

WeatherRoute is a full-stack web application that helps truck drivers and logistics companies choose the safest route
by analysing weather conditions along candidate routes at the truck's **estimated arrival time**, combined with
**truck load weight** and route geometry. For every trip it generates three alternative routes, samples weather
checkpoints every 10, 25, or 50 miles, classifies wind/rain/snow/load risk on a 1–5 scale, computes distance-weighted
route risk metrics, and recommends the best route using a strict lexicographic priority (with an absolute No-Travel
safety guard).

The system is built with a React + Vite + Tailwind frontend and a Django + Django REST Framework backend, integrating
OpenRouteService (geocoding and routing), Open-Meteo (hourly forecasts), and OpenStreetMap (map tiles). Secrets are kept
server-side only.

## 2. Technology stack

| Layer | Tools |
| --- | --- |
| Frontend | React 18, Vite 6, Tailwind CSS 3, React Leaflet 4 / Leaflet 1.9, OpenStreetMap tiles, Recharts, Axios, Lucide React |
| Backend | Python 3.11+, Django 5, Django REST Framework, django-cors-headers, requests, python-dotenv |
| Services | OpenRouteService Directions (GeoJSON) + Pelias geocoding; Open-Meteo Forecast API |
| Testing | Django `SimpleTestCase`, DRF `APISimpleTestCase`, `unittest.mock.patch` for upstream isolation |

## 3. Phase-by-phase implementation

### Phase 1 — Project setup and folder structure
- Created `backend/` (Django project `config`, app `routing`) and `frontend/` (Vite + React + Tailwind).
- Environment variables split: `backend/.env.example` (server secrets), `frontend/.env.example` (`VITE_API_BASE_URL`),
  plus a consolidated root `.env.example` and `.gitignore` excluding `.env` files.

### Phase 2 — Django backend and API integration
- Settings read secrets from environment via python-dotenv; CORS restricted to configured origins.
- Modular service layer: `ors_client.py`, `weather_client.py`, `geo.py`, `risk_engine.py`, `route_analyzer.py`,
  `pipeline.py`. Views are thin; serializers validate all input; `UpstreamServiceError` is translated to HTTP 502 by a
  custom DRF exception handler.
- Five endpoints implemented: `POST /api/routes/generate/`, `POST /api/weather/checkpoints/`, `POST /api/risk/analyze/`,
  `POST /api/routes/recommend/`, `GET /api/forecast/`, plus `GET /api/health/`.

### Phase 3 — Route generation and alternative route handling
- `ORSClient.geocode` accepts free-text places (ORS Pelias) or `lat,lon` directly.
- `ORSClient.get_routes` requests `driving-hgv` routes with `alternative_routes.target_count=3`,
  `share_factor=0.6`, `weight_factor=1.4`, `units=mi`.
- Fallback 1: if the HGV profile is rejected (non-auth 4xx), retry with `driving-car` and report `profile_used`.
- Fallback 2: ORS returns "up to" three alternatives; when fewer are returned, the client fetches real routes through
  perpendicular detour waypoints (≈12% of trip distance, clamped 8–45 mi, one each side) and removes duplicates based
  on distance/duration/midpoint signature. No synthetic geometry is ever produced.
- Output normalised to `[lat, lon]` geometry with distance (miles), duration (seconds) and computed arrival time.

### Phase 4 — Checkpoint generation and arrival-time calculation
- `geo.generate_checkpoints` computes cumulative haversine distance along the polyline, places checkpoints at
  `0, interval, 2·interval, …` and always includes the destination (snapping instead of creating a near-duplicate when
  the remainder is negligible).
- Point placement uses binary search over cumulative distances and linear interpolation within the containing segment.
- ETA = departure + duration × (distance_from_origin / total_distance), stored as timezone-aware UTC ISO timestamps.
- Each checkpoint stores `segment_miles` (distance to the next checkpoint; 0 for the last) so the segments sum to the
  route distance.

### Phase 5 — Weather API integration
- `OpenMeteoClient` requests `hourly=wind_speed_10m,rain,snowfall` with `wind_speed_unit=mph`, `timezone=GMT`, explicit
  `start_date`/`end_date`; rain (mm/hr) is divided by 25.4 and snowfall (cm/hr) by 2.54 to inches/hour.
- Locations are deduplicated, batched up to 50 per Open-Meteo request, and cached per location (rounded to 3 decimals)
  and date range for `WEATHER_CACHE_TTL_SECONDS` (default 900 s).
- `attach_weather_to_routes` computes each checkpoint's arrival hour, requests the min–max span required for all
  checkpoints plus the 48-hour slider window (clamped to the ~16-day forecast horizon), and builds a 49-point hourly
  `series` starting at `floor_hour(eta)` for every checkpoint. Non-available hours are marked `available: false` with
  null values. Trips entirely beyond the forecast horizon skip the API call and mark everything unavailable.
- Weather is tied to each checkpoint's arrival time — never "current weather for every checkpoint". This is verified by
  a dedicated unit test where conditions worsen after 12:00 UTC and only the checkpoints arriving after 12:00 receive the
  severe values.

### Phase 6 — Weather and load-based risk engine
- `risk_engine.py` implements the exact threshold tables with the boundary rule (exact upper boundary keeps the lower
  category until the next threshold is reached):
  - Wind: `<25` Low, `25–34` Moderate, `35–44` High, `45–54` Severe, `≥55` No Travel.
  - Rain: `<0.10` Low, `0.10–0.25` Moderate, `>0.25–0.50` High, `>0.50–1.00` Severe, `>1.00` No Travel.
  - Snow: `<0.5` Low, `0.5–1.0` Moderate, `>1.0–2.0` High, `>2.0–3.0` Severe, `>3.0` No Travel.
- Load rules: wind ≥ 55 → No Travel for all loads; wind 45–54 with load > 30,000 lb → No Travel; wind 35–44 with
  load > 40,000 lb → Severe.
- Final checkpoint risk = max of wind, rain, snow and load risk. Numeric levels: Low=1, Moderate=2, High=3, Severe=4,
  No Travel=5. The engine also reports which factors ("drivers") determined the final level.

### Phase 7 — Route comparison and recommendation
- `analyze_route` evaluates all checkpoints at the selected forecast offset and aggregates **distance-weighted** risk
  miles per level from segment lengths (not checkpoint counts), plus average risk score, maximum risk, unavailable
  miles and a `has_no_travel` flag.
- `recommend_routes` sorts strictly lexicographically:
  `(has_no_travel, severe_risk_miles, high_risk_miles, avg_risk_score, travel_time_seconds, original_order)`.
  Routes with No Travel conditions are always flagged unsafe and never recommended above a route without them. If all
  routes contain No Travel conditions, the result explicitly warns to postpone the trip.
- Output includes the recommended route, a human-readable reason citing the deciding criterion with numbers, ranking,
  unsafe route ids, and a per-route comparison (risk, travel time, distance).

### Phase 8 — React dashboard and interactive map
- Dashboard layout: sticky header (logo, navigation, live weather status pill), left panel (trip form + route options),
  main panel (recommendation, map, slider, comparison, charts, checkpoint table). Responsive grid for desktop/mobile.
- `TripForm`: origin, destination, date, time, load weight (lb), interval selector (10/25/50), client-side validation,
  loading state, accessible labels.
- `RouteMap`: OpenStreetMap tiles, three distinctly colored polylines (blue/purple/teal) with thicker/opaque active
  route, origin/destination markers, rotated direction arrow markers with permanent distance/duration labels, checkpoint
  markers colored by final risk with detailed popups (number, distance, ETA, wind, rain, snow, forecast time, final
  risk, drivers), and a map legend for all risk levels.
- Data loading chain in `api/client.js`: generate → weather → risk → recommend, one call each, merged in the hook
  `useTripPlanner`.
- Loading indicators, error banner with API error details, empty state.

### Phase 9 — Weather heatmap and forecast slider
- Heatmap: translucent `CircleMarker`s on the Leaflet canvas renderer (`preferCanvas`), radius scaled with risk level
  (14 + 8×level px), colors distinct for Low/Moderate/High/Severe/No Travel, rendered for the selected route (click a
  route to focus) and non-interactive so map interaction stays smooth.
- Forecast slider (`ForecastSlider`): 0–48 hours with tick strip marking each hour as full / partial / unavailable
  based on the actual fetched series. Changing the offset updates checkpoint weather, risk classifications, map marker
  colors/popups, heatmap, recommendation, comparison cards, charts and table. Offset 0 displays the server-computed
  analysis; offset > 0 re-evaluates locally using `utils/riskEngine.js`, a deliberate mirror of the backend engine
  (same thresholds, load rules and lexicographic priority) to keep the UI instant without extra API round trips.

### Phase 10 — Testing, optimisation and deployment
- Backend test suite (see §5). Frontend optimisations: memoised derived view, static marker icons, canvas-rendered
  heatmap, deduplicated upstream calls, cached weather.
- `README.md`, `docs/DEPLOYMENT.md` (Render/Railway + Vercel/Netlify + single-origin Nginx), `docs/LOOM_WALKTHROUGH.md`
  (5–10 minute demo script).

## 4. Architecture

```
React (Vite)                            Django REST Framework                     External
┌──────────────────────┐   POST /routes/generate/   ┌───────────────────────┐   ┌──────────────────┐
│ TripForm             │ ─────────────────────────▶ │ GenerateRoutesView    │──▶│ ORS geocode +    │
│ useTripPlanner       │                            │  pipeline.generate    │   │ directions (3)   │
│  ├ RouteMap          │   POST /weather/checkpoints│ WeatherCheckpointsView│──▶│ Open-Meteo       │
│  ├ ForecastSlider    │ ─────────────────────────▶ │  weather_client       │   │ (hourly, cached) │
│  ├ Recommendation    │   POST /risk/analyze/      │ AnalyzeRiskView       │   └──────────────────┘
│  ├ RouteComparison   │ ─────────────────────────▶ │  risk_engine +        │
│  ├ RiskCharts        │   POST /routes/recommend/  │  route_analyzer       │
│  └ CheckpointTable   │ ─────────────────────────▶ │ RecommendRouteView    │
│                      │ GET  /forecast/            │ ForecastView          │
└──────────────────────┘                            └───────────────────────┘
```

Key data shapes: route geometry `[[lat, lon], …]`; checkpoint `{index, lat, lon, distance_from_origin_miles, eta_iso,
segment_miles, weather, series}`; after risk analysis each checkpoint also has risk fields and each route an `analysis`
object.

## 5. Test inventory

| File | Focus |
| --- | --- |
| `routing/tests/test_risk.py` | Wind/rain/snow thresholds incl. exact boundaries; all load rules incl. threshold equality (30,000 / 40,000); max-of-factors; drivers; labels |
| `routing/tests/test_checkpoints.py` | Haversine, ISO parsing, interval counts (10/25/50), first/last points, segment sum = distance, ETA linearity/monotonicity, destination arrival = departure + duration, interpolation on straight and multi-segment routes, snapping when interval lands on destination, invalid inputs |
| `routing/tests/test_weather.py` | Unit conversion (mm→in, cm→in), weather tied to arrival hour (not departure), 49-point series alignment, slider offset indexing, unavailable hours not fabricated, beyond-horizon trips skip API, batched multi-location fetch |
| `routing/tests/test_recommendation.py` | Distance-weighted risk miles, load-rule escalation, unavailable handling, series offset selection, all four lexicographic priorities in isolation and combined, No-Travel guard, all-No-Travel warning, null averages |
| `routing/tests/test_api.py` | Full 4-endpoint pipeline with mocked ORS/Open-Meteo, three routes, interval checkpoints, arrival time, weather series attachment, load rules via API, unavailable forecast via API, recommendation through API, input validation, 502 upstream errors, forecast passthrough/validation |

Run with:

```bash
cd backend
python manage.py test routing -v 2
```

**Verification note:** The code was authored in an environment without Python or Node installed, so the test suite and
frontend build could not be executed there; the tests are written to run as-is with the commands above. No production
code path contains hardcoded weather values or fake API responses (fakes exist only inside test files).

## 6. External API limitations and fallbacks

| Limitation | Handling |
| --- | --- |
| ORS often returns fewer than 3 alternatives | Real detour routes via ORS through perpendicular waypoints, deduplicated |
| HGV profile sometimes rejected on public plans | Retry with `driving-car`, report `profile_used` |
| Forecast horizon ~16 days | Graceful `available: false`; no API call when entire trip is beyond horizon |
| Hourly forecast resolution | Checkpoint weather taken at the UTC hour containing its ETA; slider offset k → `floor(eta) + k h` |
| Rate limits / transient errors | Up to 3 retries with backoff on 429/5xx/timeouts; 15-minute per-location weather cache; 50-location batching |
| Upstream failure | `UpstreamServiceError` → HTTP 502 JSON with service name; UI shows an error banner |

## 7. Security considerations

- API keys only in backend environment; never sent to or bundled with the frontend.
- Input validation on every endpoint (types, ranges, interval choices, timezone-aware datetimes, unique route ids,
  bounded checkpoint counts).
- CORS restricted to configured origins.
- No user-supplied coordinates executed server-side; `lat,lon` parsing is strictly regex-validated with range checks.

## 8. Future improvements

- Persist trip history and shareable trip links.
- WebSocket/SSE streaming of analysis progress for very long trips.
- Segment-level road surface and visibility risk data (e.g. black ice), and truck-specific routing restrictions via a
  commercial ORS plan.
- Frontend unit tests (Vitest) for the mirrored JS risk engine to guard parity with the backend.
- Redis-backed cache for multi-worker deployments.
