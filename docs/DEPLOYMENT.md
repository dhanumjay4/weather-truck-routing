# Deployment Guide

The app has two stateless pieces: a Django API and a static Vite build. You can host them on any platform that supports
Python and static sites.

Deployment files already in the repo:

| File | Purpose |
| --- | --- |
| `render.yaml` | Render Blueprint: creates the API web service and the static frontend in one go |
| `backend/Procfile` | Generic process definition (`gunicorn config.wsgi:application`) for Railway/Heroku-style hosts |
| `backend/requirements.txt` | Includes `gunicorn` on non-Windows platforms |
| `frontend/vercel.json` | Vercel build settings + SPA rewrite |
| `frontend/netlify.toml` | Netlify build settings + SPA redirect |

## 0. Fastest path — Render Blueprint (both services, free tier)

`plan: free` is set for the API; static sites are free. Free API instances sleep after ~15 minutes idle, so the first
request after a pause can take up to a minute to wake.

1. Put this project in a GitHub/GitLab/Bitbucket repository (private is fine).
2. In the Render dashboard choose **New → Blueprint**, pick the repository and apply. `render.yaml` creates
   `weatherroute-api-dhanumjay4` (Python) and `weatherroute-web-dhanumjay4` (static site).
3. Render prompts for only two values:
   - `ORS_API_KEY` — your OpenRouteService token.
   - `VITE_API_BASE_URL` — `https://weatherroute-api-dhanumjay4.onrender.com/api` (use the exact API URL Render shows, including `/api`).
4. `CORS_ALLOWED_ORIGINS` is wired automatically from the frontend service's `RENDER_EXTERNAL_URL`, and
   `RENDER_EXTERNAL_HOSTNAME` is appended to `ALLOWED_HOSTS` in `settings.py`.
5. If Render reports that a service name is already taken, change `name:` for both services in `render.yaml` (keep the
   `fromService.name` reference matching the frontend service name), commit and re-apply.
6. Open the frontend URL and plan a trip. If you later change the frontend URL, redeploy the API so CORS picks up the
   new value; if you change the API URL, update `VITE_API_BASE_URL` and redeploy the static site (Vite bakes it in at
   build time).

The manual per-platform steps below are equivalent if you prefer to create the services by hand.

## 1. Backend (Django) — Render / Railway / any WSGI host

### Prepare the service

- Root directory: `backend`
- Build command:
  ```bash
  pip install -r requirements.txt gunicorn
  ```
- Start command:
  ```bash
  gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --timeout 120
  ```
- Health check path: `/api/health/`

### Environment variables (set in the host dashboard, never commit)

| Variable | Value |
| --- | --- |
| `DJANGO_SECRET_KEY` | long random string |
| `DJANGO_DEBUG` | `false` |
| `DJANGO_ALLOWED_HOSTS` | `your-backend.onrender.com` |
| `CORS_ALLOWED_ORIGINS` | `https://your-frontend.vercel.app` |
| `ORS_API_KEY` | your OpenRouteService token (from https://account.heigit.org/) |
| `ORS_BASE_URL` | `https://api.heigit.org` |
| `ORS_PROFILE` | `driving-hgv` |
| `ORS_FALLBACK_PROFILE` | `driving-car` |
| `OPEN_METEO_BASE_URL` | `https://api.open-meteo.com` |
| `WEATHER_CACHE_TTL_SECONDS` | `900` |
| `UPSTREAM_HTTP_TIMEOUT_SECONDS` | `20` |

Notes:
- No migrations are needed (no models). If you add models later, add `python manage.py migrate --noinput` to the start
  command.
- `gunicorn` is installed on the server with the extra argument above because it is not needed on local Windows.
- The default `LocMemCache` is per-process; for multi-worker deployments weather caching is duplicated per worker, which
  is acceptable for this use-case (or swap in Redis via `CACHES` in `settings.py`).
- The free tier of hosts may sleep; the first request after idle can take several seconds.
- The API returns `502` with `{"detail", "service"}` if ORS times out or the key is rejected, and HTTP `400` for invalid
  input. Check the host logs if requests fail.

### Verify

```bash
curl https://your-backend.onrender.com/api/health/
curl "https://your-backend.onrender.com/api/forecast/?latitude=41.87&longitude=-87.62&start_date=2026-12-17&end_date=2026-12-17"
```

## 2. Frontend (Vite static build) — Vercel / Netlify / Cloudflare Pages

### Build settings

- Root directory: `frontend`
- Install command: `npm install`
- Build command: `npm run build`
- Output directory: `dist`
- Node version: 18+ (20 recommended)

### Environment variable

| Variable | Value |
| --- | --- |
| `VITE_API_BASE_URL` | `https://your-backend.onrender.com/api` |

`VITE_API_BASE_URL` is baked in at build time, so set it **before** building/redeploying. Make sure the backend's
`CORS_ALLOWED_ORIGINS` contains the exact frontend origin (scheme + host, no trailing slash).

### SPA routing

The app is a single page; no router is used, but if you add routes, add a rewrite `/* -> /index.html` (Netlify
`_redirects` or Vercel rewrites). For the current single page no rewrite is required.

### Verify

1. Open the frontend URL.
2. Plan a short trip (e.g. `Chicago, IL` → `Milwaukee, WI`, departure 1–2 hours from now).
3. Confirm three colored routes, checkpoint markers, popups, the heatmap, the slider (0–48h) and the comparison charts.
4. Open DevTools → Network and confirm requests go to `https://your-backend.onrender.com/api/...` with no CORS errors.

## 3. Alternative: single-origin deployment

Build the frontend (`npm run build`) and serve `frontend/dist` from any static server or CDN, or put Nginx in front of
both:

```nginx
server {
  listen 80;
  server_name example.com;

  location /api/ {
    proxy_pass http://127.0.0.1:8000/api/;
    proxy_set_header Host $host;
    proxy_read_timeout 120s;
  }

  location / {
    root /var/www/weather-truck-routing/frontend/dist;
    try_files $uri $uri/ /index.html;
  }
}
```

With same-origin hosting you can set `VITE_API_BASE_URL=/api` (or leave it empty) and no CORS configuration is needed.

## 4. Deployment checklist

- [ ] `ORS_API_KEY` set on backend and never present in frontend code or bundles
- [ ] `DJANGO_DEBUG=false` and a strong `DJANGO_SECRET_KEY`
- [ ] Backend `CORS_ALLOWED_ORIGINS` contains the frontend origin
- [ ] Frontend `VITE_API_BASE_URL` points to the backend `/api` base URL
- [ ] Backend health endpoint returns `{"status": "ok"}`
- [ ] Backend tests pass in a Python environment (`python manage.py test routing`)
- [ ] Frontend build succeeds (`npm run build`)
- [ ] Smoke test: plan a trip, move the slider, click a checkpoint marker, switch routes
