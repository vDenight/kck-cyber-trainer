import contextlib
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import StreamingResponse

from kck_cyber_trainer.camera.manager import CameraManager, get_camera_manager
from kck_cyber_trainer.camera.models import (
    CameraConfig,
    CameraConfigInput,
    CameraId,
    CameraStatus,
)

router = APIRouter(prefix="/api/cameras", tags=["cameras"])

_MJPEG_BOUNDARY = b"frame"


@router.get("/config")
async def get_all_camera_configs(
    manager: Annotated[CameraManager, Depends(get_camera_manager)],
) -> dict[CameraId, CameraConfig]:
    return {cam_id: cam.config for cam_id, cam in manager.cameras.items()}


@router.put("/{camera_id}/config")
async def configure_camera(
    camera_id: CameraId,
    config: CameraConfigInput,
    manager: Annotated[CameraManager, Depends(get_camera_manager)],
    auto_start: bool = True,
) -> CameraConfig:
    return await manager[camera_id].configure(config, auto_start=auto_start)


@router.get("/status")
async def get_all_camera_statuses(
    manager: Annotated[CameraManager, Depends(get_camera_manager)],
) -> dict[CameraId, CameraStatus]:
    return {cam_id: cam.status() for cam_id, cam in manager.cameras.items()}


@router.post("/{camera_id}/start")
async def start_camera(
    camera_id: CameraId,
    manager: Annotated[CameraManager, Depends(get_camera_manager)],
) -> CameraStatus:
    return await manager[camera_id].start()


@router.post("/{camera_id}/stop")
async def stop_camera(
    camera_id: CameraId,
    manager: Annotated[CameraManager, Depends(get_camera_manager)],
) -> CameraStatus:
    return await manager[camera_id].stop()


@router.get("/{camera_id}/snapshot")
async def get_camera_snapshot(
    camera_id: CameraId,
    manager: Annotated[CameraManager, Depends(get_camera_manager)],
) -> Response:
    frame = manager[camera_id].latest_frame
    if frame is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"No frame available yet for camera '{camera_id}'",
        )
    return Response(
        content=frame.jpeg_bytes,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-store",
            "X-Frame-Seq": str(frame.seq),
            "X-Frame-Timestamp-Ms": f"{frame.timestamp_ms:.2f}",
        },
    )


@router.get("/{camera_id}/stream")
async def stream_camera(
    camera_id: CameraId,
    manager: Annotated[CameraManager, Depends(get_camera_manager)],
) -> StreamingResponse:
    camera = manager[camera_id]
    if not camera.is_running:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Camera '{camera_id}' is not running. "
                f"Start it via POST /api/cameras/{camera_id}/start first."
            ),
        )

    async def frame_stream() -> AsyncIterator[bytes]:
        boundary_line = b"--" + _MJPEG_BOUNDARY + b"\r\n"
        yield boundary_line
        async with contextlib.aclosing(camera.subscribe()) as frames:
            async for frame in frames:
                header = (
                    b"Content-Type: image/jpeg\r\n"
                    + f"Content-Length: {len(frame.jpeg_bytes)}\r\n\r\n".encode("ascii")
                )
                yield header + frame.jpeg_bytes + b"\r\n" + boundary_line

    return StreamingResponse(
        frame_stream(),
        media_type=f"multipart/x-mixed-replace; boundary={_MJPEG_BOUNDARY.decode('ascii')}",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
        },
    )
