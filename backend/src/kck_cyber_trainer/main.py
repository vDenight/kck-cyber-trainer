from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from kck_cyber_trainer.api import camera_router
from kck_cyber_trainer.camera.manager import CameraManager
from kck_cyber_trainer.settings import Settings
from kck_cyber_trainer.settings import settings as default_settings


def create_app(
    *,
    settings: Settings | None = None,
    camera_manager: CameraManager | None = None,
) -> FastAPI:
    app_settings = settings or default_settings
    manager = camera_manager or CameraManager(app_settings)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncGenerator[None]:
        application.state.camera_manager = manager
        try:
            yield
        finally:
            await manager.shutdown()

    application = FastAPI(title="KCK Cyber Trainer Backend", lifespan=lifespan)
    application.state.camera_manager = manager
    application.include_router(camera_router)

    @application.get("/")
    async def read_root() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()


def main() -> None:
    uvicorn.run(
        "kck_cyber_trainer.main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
        timeout_graceful_shutdown=int(default_settings.CAMERA_SHUTDOWN_TIMEOUT_S),
    )


if __name__ == "__main__":
    main()
