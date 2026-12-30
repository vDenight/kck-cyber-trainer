from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections import deque
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from urllib.parse import urlsplit

import httpx
from fastapi import Request

from kck_cyber_trainer.camera.mjpeg import (
    MjpegStreamError,
    extract_boundary,
    iter_mjpeg_frames,
)
from kck_cyber_trainer.camera.models import (
    CameraConfig,
    CameraConfigInput,
    CameraId,
    CameraState,
    CameraStatus,
    RawFrame,
)
from kck_cyber_trainer.settings import Settings
from kck_cyber_trainer.settings import settings as default_settings

logger = logging.getLogger(__name__)

FrameStreamFn = Callable[[CameraId, str, asyncio.Event], AsyncIterator[RawFrame]]


def get_camera_manager(request: Request) -> CameraManager:
    manager: CameraManager = request.app.state.camera_manager
    return manager


def _config_from_url(camera_id: CameraId, url: str) -> CameraConfig:
    parsed = urlsplit(url)
    port = (
        parsed.port
        if parsed.port is not None
        else (443 if parsed.scheme == "https" else 80)
    )
    return CameraConfig(
        camera_id=camera_id,
        ip=parsed.hostname or "",
        port=port,
        url=url,
        target_fps=None,
    )


async def stream_mjpeg(
    client: httpx.AsyncClient,
    camera_id: CameraId,
    url: str,
    stop_event: asyncio.Event,
    settings: Settings = default_settings,
) -> AsyncIterator[RawFrame]:
    """Stream raw JPEG frames from an HTTP MJPEG endpoint using httpx."""
    seq = 0
    async with client.stream("GET", url) as response:
        response.raise_for_status()
        boundary = extract_boundary(response.headers.get("content-type"))
        async for jpeg_bytes in iter_mjpeg_frames(
            response.aiter_bytes(),
            boundary=boundary,
            max_frame_size=settings.CAMERA_MAX_FRAME_BYTES,
        ):
            if stop_event.is_set():
                break
            seq += 1
            yield RawFrame(
                camera_id=camera_id,
                jpeg_bytes=jpeg_bytes,
                timestamp_ms=time.monotonic() * 1000.0,
                seq=seq,
            )


class CameraStream:
    """Manages one camera's async ingestion task, latest frame, and subscriber fan-out."""

    def __init__(
        self,
        camera_id: CameraId,
        url: str,
        stream_fn: FrameStreamFn,
        settings: Settings = default_settings,
    ) -> None:
        self.camera_id = camera_id
        self.config = _config_from_url(camera_id, url)
        self.latest_frame: RawFrame | None = None

        self._stream_fn = stream_fn
        self._settings = settings
        self._state = CameraState.STOPPED
        self._frames_received = 0
        self._last_error: str | None = None
        self._frame_times: deque[float] = deque(maxlen=settings.CAMERA_FPS_WINDOW_SIZE)

        self._stop_event = asyncio.Event()
        self._stop_event.set()
        self._task: asyncio.Task[None] | None = None
        self._subscribers: set[asyncio.Queue[RawFrame | None]] = set()

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def configure(
        self,
        cfg: CameraConfigInput,
        *,
        auto_start: bool = True,
    ) -> CameraConfig:
        new_url = f"http://{cfg.ip}:{cfg.port}{self._settings.CAMERA_STREAM_PATH}"
        url_changed = new_url != self.config.url
        self.config = CameraConfig(
            camera_id=self.camera_id,
            ip=str(cfg.ip),
            port=cfg.port,
            url=new_url,
            target_fps=cfg.target_fps,
        )
        if url_changed:
            was_running = self.is_running
            if was_running:
                await self.stop()
            self.latest_frame = None
            if was_running or auto_start:
                await self.start()
        elif auto_start and not self.is_running:
            await self.start()
        return self.config

    async def start(self) -> CameraStatus:
        if not self.is_running:
            self._stop_event = asyncio.Event()
            self._last_error = None
            self._state = CameraState.CONNECTING
            self._frame_times.clear()
            self._task = asyncio.create_task(
                self._run(),
                name=f"camera-{self.camera_id}",
            )
        return self.status()

    async def stop(self) -> CameraStatus:
        self._stop_event.set()
        task, self._task = self._task, None
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(
                    asyncio.gather(task, return_exceptions=True),
                    timeout=self._settings.CAMERA_SHUTDOWN_TIMEOUT_S,
                )
        self._state = CameraState.STOPPED
        self._frame_times.clear()
        self._push(None)
        return self.status()

    def status(self) -> CameraStatus:
        fps = 0.0
        if self._state == CameraState.STREAMING and len(self._frame_times) >= 2:
            span = self._frame_times[-1] - self._frame_times[0]
            if span > 0.0:
                fps = round((len(self._frame_times) - 1) / span, 2)

        return CameraStatus(
            camera_id=self.camera_id,
            url=self.config.url,
            state=self._state,
            fps=fps,
            frames_received=self._frames_received,
            last_error=self._last_error,
        )

    async def subscribe(self) -> AsyncGenerator[RawFrame]:
        """Yield latest frames, dropping stale frames if the consumer falls behind."""
        queue: asyncio.Queue[RawFrame | None] = asyncio.Queue(maxsize=1)
        self._subscribers.add(queue)
        last_seq = -1
        try:
            if self.latest_frame is not None and self.is_running:
                last_seq = self.latest_frame.seq
                yield self.latest_frame

            while self.is_running:
                frame = await queue.get()
                if frame is None:
                    break
                if frame.seq != last_seq:
                    last_seq = frame.seq
                    yield frame
        finally:
            self._subscribers.discard(queue)

    def _push(self, item: RawFrame | None) -> None:
        for queue in list(self._subscribers):
            if queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
            with contextlib.suppress(asyncio.QueueFull):
                queue.put_nowait(item)

    async def _run(self) -> None:
        delay = self._settings.CAMERA_RECONNECT_BASE_DELAY_S
        last_published_at: float | None = None
        try:
            while not self._stop_event.is_set():
                self._state = CameraState.CONNECTING
                try:
                    async for frame in self._stream_fn(
                        self.camera_id,
                        self.config.url,
                        self._stop_event,
                    ):
                        if self._stop_event.is_set():
                            break
                        self._state = CameraState.STREAMING
                        self._last_error = None
                        delay = self._settings.CAMERA_RECONNECT_BASE_DELAY_S

                        now = time.monotonic()
                        target_fps = self.config.target_fps
                        if (
                            target_fps is not None
                            and last_published_at is not None
                            and now - last_published_at < 1.0 / target_fps
                        ):
                            continue

                        last_published_at = now
                        self.latest_frame = frame
                        self._frames_received += 1
                        self._frame_times.append(now)
                        self._push(frame)

                    if self._stop_event.is_set():
                        break
                    error_msg = "Camera stream closed by remote host"
                except asyncio.CancelledError:
                    raise
                except (
                    httpx.HTTPError,
                    MjpegStreamError,
                    OSError,
                    RuntimeError,
                ) as exc:
                    if self._stop_event.is_set():
                        break
                    error_msg = str(exc) or exc.__class__.__name__

                self._state = CameraState.ERROR
                self._last_error = error_msg
                logger.warning(
                    "Camera %s error (%s); reconnecting in %.1fs",
                    self.camera_id,
                    error_msg,
                    delay,
                )
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._stop_event.wait(), timeout=delay)
                    break
                delay = min(delay * 2.0, self._settings.CAMERA_RECONNECT_MAX_DELAY_S)
        finally:
            self._state = CameraState.STOPPED
            self._push(None)


class CameraManager:
    """Owns the shared httpx.AsyncClient and CameraStream instances."""

    def __init__(
        self,
        settings: Settings = default_settings,
        *,
        http_client: httpx.AsyncClient | None = None,
        stream_fn: FrameStreamFn | None = None,
    ) -> None:
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(settings.CAMERA_TIMEOUT_S),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=4),
        )
        fn = stream_fn or (
            lambda cam_id, url, stop: stream_mjpeg(
                self._client,
                cam_id,
                url,
                stop,
                settings,
            )
        )
        urls = {
            CameraId.FRONT: settings.FRONT_CAMERA_URL,
            CameraId.SIDE: settings.SIDE_CAMERA_URL,
        }
        self.cameras: dict[CameraId, CameraStream] = {
            cam_id: CameraStream(cam_id, url, fn, settings)
            for cam_id, url in urls.items()
        }

    def __getitem__(self, camera_id: CameraId) -> CameraStream:
        return self.cameras[camera_id]

    async def shutdown(self) -> None:
        await asyncio.gather(*(cam.stop() for cam in self.cameras.values()))
        if self._owns_client:
            await self._client.aclose()
