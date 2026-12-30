import asyncio
import contextlib
from collections.abc import AsyncIterator
from ipaddress import IPv4Address

import cv2
import httpx
import numpy as np

from kck_cyber_trainer.camera.manager import CameraStream, stream_mjpeg
from kck_cyber_trainer.camera.models import (
    CameraConfigInput,
    CameraId,
    CameraState,
    RawFrame,
)
from kck_cyber_trainer.mock_webcam import MockWebcamTransport
from kck_cyber_trainer.settings import Settings


def _make_real_jpeg(
    color_bgr: tuple[int, int, int], width: int = 32, height: int = 24
) -> bytes:
    img = np.zeros((height, width, 3), dtype=np.uint8)
    img[:, :] = color_bgr
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


async def test_stream_mjpeg_yields_frames_and_stops() -> None:
    url = "http://mock-cam.local/video"
    frames = [_make_real_jpeg((10, 20, 30)), _make_real_jpeg((40, 50, 60))]
    transport = MockWebcamTransport({url: frames}, fps=200.0, loop=True)

    stop_event = asyncio.Event()
    received: list[RawFrame] = []
    async with httpx.AsyncClient(transport=transport) as client:
        async for frame in stream_mjpeg(client, CameraId.FRONT, url, stop_event):
            received.append(frame)
            if len(received) >= 3:
                stop_event.set()

    assert len(received) == 3
    assert [f.seq for f in received] == [1, 2, 3]
    assert all(f.camera_id == CameraId.FRONT for f in received)


async def test_stream_reconnects_after_transient_error_and_stops_cleanly() -> None:
    attempts = 0
    frame_bytes = _make_real_jpeg((0, 128, 255))

    async def flaky_stream(
        camera_id: CameraId,
        _url: str,
        stop_event: asyncio.Event,
    ) -> AsyncIterator[RawFrame]:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.ConnectError("Camera unreachable")
        seq = 0
        while not stop_event.is_set():
            seq += 1
            yield RawFrame(
                camera_id=camera_id,
                jpeg_bytes=frame_bytes,
                timestamp_ms=float(seq * 10),
                seq=seq,
            )
            await asyncio.sleep(0.005)

    fast_settings = Settings(
        CAMERA_RECONNECT_BASE_DELAY_S=0.01,
        CAMERA_RECONNECT_MAX_DELAY_S=0.05,
    )
    camera = CameraStream(
        CameraId.FRONT,
        "http://flaky.local/video",
        flaky_stream,
        fast_settings,
    )

    await camera.start()
    try:
        for _ in range(100):
            if (
                camera.status().state == CameraState.STREAMING
                and camera.status().frames_received >= 2
            ):
                break
            await asyncio.sleep(0.01)

        status = camera.status()
        assert status.state == CameraState.STREAMING
        assert attempts == 2
        assert status.frames_received >= 2
        assert status.last_error is None
    finally:
        stopped_status = await camera.stop()

    assert stopped_status.state == CameraState.STOPPED
    assert not camera.is_running


async def test_stream_drops_stale_frames_for_slow_subscriber() -> None:
    url = "http://fast-cam.local/video"
    frames = [_make_real_jpeg((i * 20, 0, 0)) for i in range(1, 6)]
    transport = MockWebcamTransport({url: frames}, fps=500.0, loop=True)

    async with httpx.AsyncClient(transport=transport) as client:
        camera = CameraStream(
            CameraId.SIDE,
            url,
            lambda cam_id, cam_url, stop: stream_mjpeg(client, cam_id, cam_url, stop),
        )
        await camera.start()
        try:
            seen_seqs: list[int] = []
            async with contextlib.aclosing(camera.subscribe()) as stream:
                async for frame in stream:
                    seen_seqs.append(frame.seq)
                    if len(seen_seqs) == 1:
                        await asyncio.sleep(0.04)  # Simulate slow consumer
                    else:
                        break

            assert len(seen_seqs) == 2
            assert seen_seqs[1] > seen_seqs[0] + 1
            assert len(camera._subscribers) == 0
        finally:
            await camera.stop()


async def test_stream_respects_target_fps_cap_without_blocking() -> None:
    url = "http://127.0.0.1:8081/video"
    frames = [_make_real_jpeg((0, i * 40, 0)) for i in range(1, 5)]
    transport = MockWebcamTransport({url: frames}, fps=500.0, loop=True)

    async with httpx.AsyncClient(transport=transport) as client:
        camera = CameraStream(
            CameraId.FRONT,
            url,
            lambda cam_id, cam_url, stop: stream_mjpeg(client, cam_id, cam_url, stop),
        )
        await camera.configure(
            CameraConfigInput(ip=IPv4Address("127.0.0.1"), port=8081, target_fps=15.0),
            auto_start=False,
        )
        await camera.start()
        try:
            await asyncio.sleep(0.25)
            status = camera.status()
            assert status.state == CameraState.STREAMING
            assert camera.config.target_fps == 15.0
            assert 2 <= status.frames_received <= 8
        finally:
            await camera.stop()
