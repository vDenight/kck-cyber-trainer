# Cyber Trainer — Frontend

Vue 3 + TypeScript single-page app that runs in the browser on the training laptop. It shows the exercise list and the
live workout screen. Pose estimation and technique analysis run in the backend; the frontend talks to it over a
WebSocket.

## Prerequisites

* **Node.js 24** (pinned in `.node-version`)
* **pnpm** (version pinned in `package.json` → `packageManager`)

## Setup

All frontend commands are executed from the `frontend/` directory:

```bash
cd frontend
pnpm install
```

## Running the Dev Server

Start the backend first (see `backend/README.md`), then:

```bash
pnpm dev
```

The app is served on `http://localhost:5173`. The dev server proxies every `/api/*` request, including the WebSocket at
`/api/ws`, to the backend on `http://127.0.0.1:8000`, so no CORS configuration is needed. Override the target with
`BACKEND_URL=http://host:port pnpm dev`.

## Development Commands

| Command           | Description                                                          |
|:------------------|:---------------------------------------------------------------------|
| `pnpm dev`        | Starts the Vite dev server with hot reload.                          |
| `pnpm test`       | Runs the Vitest unit tests once (`pnpm test:unit` for watch mode).   |
| `pnpm type-check` | Runs `vue-tsc` type checking.                                        |
| `pnpm check`      | Runs all CI quality checks: oxlint, ESLint and Prettier format check. |
| `pnpm lint`       | Auto-fixes oxlint and ESLint issues.                                 |
| `pnpm format`     | Formats `src/` with Prettier.                                        |
| `pnpm build`      | Type-checks and builds the production bundle into `dist/`.           |

> **Tip:** Run `pnpm check && pnpm type-check && pnpm test` before pushing a Pull Request to ensure your changes pass the
`.github/workflows/frontend-ci.yaml` CI check.

## Structure

```text
src/
├── api/        # WebSocket message types (contract with backend) and reconnecting socket client
├── stores/     # Pinia stores; `session` holds connection, set state, reps, faults and summary
├── views/      # Route-level screens: exercise list, workout
└── router/     # Vue Router configuration
```

## Backend Contract

All backend routes live under `/api`. The workout session uses a single WebSocket at `/api/ws`; message types are
defined in `src/api/messages.ts` and must match the backend's Pydantic schemas.

The backend owns the set state. The frontend only sends intents and renders what the backend reports:

| Direction          | Messages                                                  |
|:-------------------|:----------------------------------------------------------|
| Frontend → backend | `set.start` (with `exercise_id`), `set.stop`, `set.cancel` |
| Backend → frontend | `set.state`, `rep`, `fault` (code `B1`–`B5`), `set.summary` |
