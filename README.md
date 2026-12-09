# Cyber Trainer (KCK)

Real-time computer vision and voice-interactive exercise assistant designed to analyze and correct dumbbell hammer curl
technique in home or gym environments.

## Overview

**Cyber Trainer** uses a dual-camera setup (front and side views via smartphone IP streaming) combined with MediaPipe
Pose estimation and offline voice commands (`START`, `STOP`, `ANULUJ`) to detect posture and movement errors
in real time and provide immediate audio feedback.

## Architecture

The simplified architecture of the application is shown on a diagrams below:

![img](docs/kck_archi.jpg)
![img](docs/kck_archi2.png)

## Repository Structure

```text
kck-cyber-trainer/
├── .github/workflows/   # CI pipelines (backend-lint.yaml, frontend-ci.yaml)
├── backend/             # Python 3.13 / FastAPI / MediaPipe backend (camera ingest, pose, analysis)
├── frontend/            # Vue 3 / TypeScript web app (exercises, live workout)
└── docs/                # Architecture diagrams and technical documentation
```

## Quick Start

### Backend

All backend commands are executed from the `backend/` directory. See `backend/README.md` for full setup, environment
variables and linting instructions.

```bash
cd backend
uv sync --all-extras --dev
uv run app
```

This should by default run the application under `http://localhost:8000` url.

### Frontend

All frontend commands are executed from the `frontend/` directory. See `frontend/README.md` for prerequisites, the
backend contract and development commands.

```bash
cd frontend
pnpm install
pnpm dev
```

This serves the web app under `http://localhost:5173` and proxies `/api` requests to the backend.