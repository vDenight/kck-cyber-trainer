# Cyber Trainer — Backend

Python 3.13 backend service powered by **FastAPI**, **MediaPipe Pose**, and **OpenCV**. Handles dual-stream video
ingestion, pose landmark extraction, biomechanical error rules (`B1`–`B5`), voice command processing, and SQLite session
persistence.

## Prerequisites

* **Python 3.13** (pinned in `.python-version`; `uv` will install it automatically if missing)
* **[uv](https://docs.astral.sh/uv/getting-started/installation/)** — fast Python package and project manager, make sure
  uv is added to $PATH

### Installing `uv`

If you don't have `uv` installed yet, follow
the [official installation guide](https://docs.astral.sh/uv/getting-started/installation/) or use the standalone
installer:

* **macOS / Linux:**
  ```bash
  curl -LsSf [https://astral.sh/uv/install.sh](https://astral.sh/uv/install.sh) | sh
  ```
* **Windows (PowerShell):**
    ```powershell
    powershell -ExecutionPolicy ByPass -c "irm [https://astral.sh/uv/install.ps1](https://astral.sh/uv/install.ps1) | iex"
    ```

## Setup & Configuration

All backend commands should be run from inside the `backend/` directory:

```bash
cd backend
```

1. **Install dependencies (including dev tools):**
   ```bash
   uv sync --all-extras --dev
   ```
   This creates the `.venv` virtual environment and installs all runtime and development packages (`poethepoet`, `ruff`,
   `ty`, `pytest`).

2. **Environment variables (optional):**
   Create a `.env` file inside `backend/` to override the default camera stream URLs and synchronisation threshold
   defined in `src/kck_cyber_trainer/settings.py`:
   ```env
   FRONT_CAMERA_URL="[http://192.168.1.15:8080/video](http://192.168.1.15:8080/video)"
   SIDE_CAMERA_URL="[http://192.168.1.16:8080/video](http://192.168.1.16:8080/video)"
   MAX_SYNC_DIFF_MS=100.0
   ```

## Running the Server

Start the FastAPI development server with hot-reload on `http://127.0.0.1:8000`:

```bash
uv run app
```

*(You can also use `uv run poe dev` if configured in `pyproject.toml`.)*

## Development Commands (`poe`)

Some of the tasks shortcuts are defined via **Poe the Poet** (`poethepoet`) in `pyproject.toml` and executed through
`uv run poe <task>`:

| Command           | Description                                                                                           |
|:------------------|:------------------------------------------------------------------------------------------------------|
| `uv run pytest`   | Runs the unit and async test suite with `pytest`.                                                     |
| `uv run app`      | Starts the FastAPI server with auto-reload enabled.                                                   |
| `uv run poe lint` | Runs all CI quality checks in sequence: Ruff linter, Ruff format check, and `ty` static type checker. |
| `uv run poe fix`  | Automatically fixes safe Ruff lint issues and formats all Python files.                               |

> **Tip:** Always run `uv run poe lint` before pushing a Pull Request to ensure your changes pass the
`.github/workflows/backend-lint.yaml` CI check.

### Direct Tool Usage

If you need to run individual tools with custom flags (e.g., targeting a single file or test), invoke them directly via
`uv run`:

* `uv run ruff check .` — check for lint errors (`--fix` to auto-fix)
* `uv run ruff format --check .` — check code formatting (`uv run ruff format .` to apply)
* `uv run ty check` — run static type analysis
* `uv run pytest` — run tests (e.g., `uv run pytest -k test_name`)