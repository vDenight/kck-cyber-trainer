# Cyber Trainer (KCK)

Real-time computer vision and voice-interactive exercise assistant designed to analyze and correct dumbbell hammer curl
technique in home or gym environments.

## Overview

**Cyber Trainer** uses a dual-camera setup (front and side views via smartphone IP streaming) combined with MediaPipe
Pose estimation and offline voice commands (`START`, `STOP`, `ANULUJ`) to detect posture and movement errors
in real time and provide immediate audio feedback.

## Architecture

The simplified architecture of the application is shown on a diagram below:

![img](docs/kck_archi.jpg)

## Repository Structure

```text
kck-cyber-trainer/
├── .github/workflows/   # CI pipelines (e.g., backend-lint.yaml)
├── backend/             # Python 3.13 / FastAPI / MediaPipe backend
├── frontend/            # Client UI (live preview & post-set summary)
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

See `frontend/README.md` for start-up and configuration details.