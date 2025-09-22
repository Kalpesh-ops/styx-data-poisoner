# Styx Data Poisoner

Styx is a feature-space data poisoning toolkit that captures real HTTP(S) traffic, analyzes tracker-like behavior, and replays intelligently poisoned requests to degrade tracking/analytics data collection. It also supports image poisoning with a CLIP-guided perturbation and an invisible watermark.

Key capabilities:
- Flask dashboard with live Socket.IO updates
- Hybrid proxy (mitmproxy): protected browser mode or system-wide tunneling
- Universal traffic capture with SQLite persistence and priority scoring
- Intelligent request replay with multiple poisoning strategies and timing patterns
- Image poisoning + watermarking utilities (CLIP + LSB)
- Optional Firebase Admin integration for authentication and user sync
- Full-featured CLI to run without the web UI

## How it works
1) Capture traffic: mitmproxy intercepts requests; an addon forwards simplified flows to the feature extractor.
2) Extract features: all requests are stored in `all_traffic.db`, classified (tracker heuristics), and scored for poisoning priority.
3) Replay with poisoning: recent high-priority traffic is modified (semantic shift, parameter corruption, header spoofing, temporal distortion, feature flooding) and replayed via `aiohttp` using realistic timings.
4) Image pipeline: upload an image to run CLIP-guided optimization toward a different concept and embed an invisible watermark; progress is streamed via SSE.

## Repository structure
- `routes.py` — Flask app, Socket.IO handlers, auth, templates, image endpoints
- `system_services.py` — Orchestration of proxy/tunnel, protected browser, and poisoning campaign; exposes status and analysis
- `proxy_launcher.py` — Starts mitmproxy; provides protected browser and system-wide proxy modes; mitmproxy addon feeds the extractor
- `modules/feature_extractor.py` — Universal capture, classification, priority scoring, SQLite storage
- `modules/request_generator.py` — Async poisoning engine with multiple strategies, timing patterns, and live stats
- `modules/image_poisoning/poison_pipeline.py` — CLIP-guided perturbation and saving; `watermarker.py` embeds/extracts watermark
- `firebase_auth.py`, `config/firebase_config.py` — Optional Firebase Admin and OAuth provider configuration
- `config.py` — Environment-driven configuration; ensures required folders and DB/log paths
- `styx_cli.py` — Standalone CLI for analyze/proxy/poison/stats/preview
- `templates/`, `static/` — Web UI assets and generated image artifacts

## Requirements
- Python 3.10+
- Windows note: if builds fail for scientific packages, install “Build Tools for Visual Studio”.

Install dependencies:
- Runtime: `requirements.txt`
- Optional/dev: `dev-requirements.txt` (commented; uncomment what you need)

Key runtime deps: Flask, Flask-SocketIO, SQLAlchemy, Bcrypt, python-dotenv, mitmproxy, aiohttp, requests, psutil, torch, torchvision, numpy, Pillow, opencv-python, firebase-admin, google-cloud-firestore, PyJWT, and OpenAI CLIP via Git.

## Setup (Web Dashboard)
1) Create a virtual environment and install deps
```powershell
python -m venv .venv
. .\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
```

2) Configure environment
- Place your Firebase Admin service account JSON at repo root as `serviceAccountKey.json` (already gitignored).
- Create a `.env` file:
```
SECRET_KEY=change_me
STYX_ENV=development
FIREBASE_WEB_API_KEY=your_web_api_key
FIREBASE_AUTH_DOMAIN=your-project.firebaseapp.com
FIREBASE_PROJECT_ID=your-project-id
# Optional: DATABASE_URL=sqlite:///absolute/path/to/users.db
```

3) Run
```powershell
python run.py
```
Open `http://127.0.0.1:5000`.

4) Use the dashboard
- Register/login (local or Firebase if configured)
- Start/stop tunnel or launch protected browser
- Start/stop poisoning campaigns and view live stats
- Image poisoning: upload an image and download the poisoned result

## Setup (CLI)
Run without the web UI:
```powershell
python styx_cli.py            # interactive
python styx_cli.py proxy --mode browser --port 8080
python styx_cli.py analyze
python styx_cli.py poison --duration 30 --timing steady
python styx_cli.py preview --limit 10
```

## Configuration reference
Environment variables (`.env`):
- `STYX_ENV`: `development` (default) | `production`
- `SECRET_KEY`: Flask session secret
- `LOG_LEVEL`: default `INFO`
- `MITMPROXY_PORT_SYSTEM`: default `8080`
- `MITMPROXY_PORT_BROWSER`: default `8081`
- `MAX_CPU_USAGE`: default `80.0`
- `MAX_MEMORY_USAGE`: default `85.0`
- Firebase (optional):
  - `FIREBASE_SERVICE_ACCOUNT_PATH` (defaults to `serviceAccountKey.json`)
  - `FIREBASE_WEB_API_KEY`, `FIREBASE_PROJECT_ID`, `FIREBASE_AUTH_DOMAIN`
  - Optional OAuth: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, etc.

Files and directories:
- `all_traffic.db` — traffic DB for extractor/poisoner
- `instance/users.db` — Flask user DB (auto-created)
- `static/uploads/`, `static/poisoned/` — image IO
- `serviceAccountKey.json` — Firebase Admin key (not tracked)

## API (selected)
- `POST /api/auth/firebase` — Verify Firebase ID token and create session
- `POST /api/tunnel/start` | `/api/tunnel/stop` — Control system-wide tunnel
- `POST /api/browser/launch` — Launch protected browser behind proxy
- `POST /api/poisoning/start` | `/api/poisoning/stop` — Control poisoning campaign
- `GET  /api/traffic/analysis` — Return summary analysis and high-priority preview
- `POST /api/stream-poison` — SSE image poisoning pipeline
- `POST /api/watermark/detect` — Detect embedded Styx watermark

Socket.IO events: `system_log`, `status_update`, `request_status`, `request_traffic_stats`

## Proxy modes and certificates
- Protected browser mode: launches Chrome with proxy flags and ignores SSL errors; safest path without system changes.
- System-wide tunnel: sets OS-level proxy (Windows registry/macOS networksetup/Linux env vars). Requires permissions.
- Mitmproxy certs live under `~/.mitmproxy`. Trust the root CA for clean HTTPS interception.

## Image poisoning details
- CLIP `ViT-B/32` identifies a source concept and optimizes a small bounded perturbation toward a random different target concept, then embeds an LSB watermark with prefix `styx` and a timestamp. Output is saved to `static/poisoned/`.

## Expected from users
- Web: Login (local or Firebase), choose actions (tunnel/proxy, campaigns), optionally upload images.
- CLI: Select commands and parameters (duration, timing, port, etc.).

## Troubleshooting
- HTTPS interception fails: trust mitmproxy CA or use protected browser mode.
- Socket.IO falls back to polling: consider adding `eventlet` or `gevent` for true WebSockets (optional).
- Firebase not configured: local auth works; OAuth/Firestore sync will be limited.
- Windows build issues: upgrade `pip`; install Visual C++ Build Tools.

## License
For research and defensive purposes only. Ensure lawful, permitted use of interception and modification.