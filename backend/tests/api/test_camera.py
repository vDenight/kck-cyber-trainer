import asyncio
from collections.abc import MutableMapping
from pathlib import Path
from typing import Any

import cv2
import httpx
import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient

from kck_cyber_trainer.camera.decoder import decode_jpeg_rgb
from kck_cyber_trainer.camera.manager import CameraManager
from kck_cyber_trainer.camera.mjpeg import (
    JPEG_EOI,
    JPEG_SOI,
    extract_boundary,
    iter_mjpeg_frames,
)
from kck_cyber_trainer.camera.models import CameraId, CameraState
from kck_cyber_trainer.main import create_app
from kck_cyber_trainer.mock_webcam import (
    MockWebcamTransport,
    create_mock_webcam_app,
    load_video_jpegs,
)
from kck_cyber_trainer.settings import Settings


@pytest.fixture(scope="module")
def sample_video_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Create a small synthetic prerecorded video file for testing."""
    video_dir = tmp_path_factory.mktemp("videos")
    video_path = video_dir / "front_sample.avi"

    fourcc = cv2.VideoWriter.fourcc(*"MJPG")
    writer = cv2.VideoWriter(str(video_path), fourcc, 20.0, (64, 48))
    assert writer.isOpened()
    try:
        colors = [
            (0, 0, 255),  # Red in BGR
            (0, 255, 0),  # Green in BGR
            (255, 0, 0),  # Blue in BGR
            (0, 255, 255),  # Yellow in BGR
        ]
        for color in colors:
            frame = np.zeros((48, 64, 3), dtype=np.uint8)
            frame[:, :] = color
            writer.write(frame)
    finally:
        writer.release()

    return video_path


async def _wait_until_streaming(
    client: AsyncClient,
    camera_id: str,
    *,
    min_frames: int = 2,
    timeout_s: float = 2.0,
) -> dict[str, Any]:
    deadline = asyncio.get_running_loop().time() + timeout_s
    while asyncio.get_running_loop().time() < deadline:
        resp = await client.get("/api/cameras/status")
        assert resp.status_code == 200
        data: dict[str, Any] = resp.json()[camera_id]
        if (
            data["state"] == CameraState.STREAMING
            and data["frames_received"] >= min_frames
        ):
            return data
        await asyncio.sleep(0.01)
    raise AssertionError(
        f"Camera {camera_id} did not reach streaming state within {timeout_s}s"
    )


async def test_mock_webcam_app_serves_prerecorded_video(
    sample_video_path: Path,
) -> None:
    mock_app = create_mock_webcam_app(sample_video_path, fps=500.0, loop=False)
    async with AsyncClient(
        transport=ASGITransport(app=mock_app), base_url="http://cam"
    ) as client:
        shot = await client.get("/shot.jpg")
        assert shot.status_code == 200
        assert shot.headers["content-type"] == "image/jpeg"
        assert shot.content.startswith(JPEG_SOI)
        assert shot.content.endswith(JPEG_EOI)

        video = await client.get("/video")
        assert video.status_code == 200
        boundary = extract_boundary(video.headers["content-type"])
        assert boundary == b"frame"

        async def _single_chunk() -> Any:
            yield video.content

        frames = [
            f async for f in iter_mjpeg_frames(_single_chunk(), boundary=boundary)
        ]
        assert len(frames) == 4


async def test_camera_endpoints_connect_snapshot_and_stop(
    sample_video_path: Path,
) -> None:
    video_jpegs = load_video_jpegs(sample_video_path)
    front_url = "http://front-cam.local/video"
    side_url = "http://side-cam.local/video"

    transport = MockWebcamTransport(
        {front_url: video_jpegs, side_url: video_jpegs},
        fps=120.0,
        loop=True,
    )
    test_settings = Settings(
        FRONT_CAMERA_URL=front_url,
        SIDE_CAMERA_URL=side_url,
        CAMERA_RECONNECT_BASE_DELAY_S=0.05,
    )

    async with httpx.AsyncClient(transport=transport) as http_client:
        manager = CameraManager(test_settings, http_client=http_client)
        app = create_app(settings=test_settings, camera_manager=manager)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            # Cameras do NOT auto-connect on startup.
            all_status = await client.get("/api/cameras/status")
            assert all_status.status_code == 200
            statuses = all_status.json()
            assert statuses["front"]["state"] == CameraState.STOPPED
            assert statuses["side"]["state"] == CameraState.STOPPED

            # Snapshot & stream reject cleanly before camera is started.
            assert (await client.get("/api/cameras/front/snapshot")).status_code == 503
            assert (await client.get("/api/cameras/front/stream")).status_code == 409

            # Connect front camera via endpoint.
            start_resp = await client.post("/api/cameras/front/start")
            assert start_resp.status_code == 200
            assert start_resp.json()["state"] in {
                CameraState.CONNECTING,
                CameraState.STREAMING,
            }

            status = await _wait_until_streaming(client, "front", min_frames=3)
            assert status["frames_received"] >= 3

            # Snapshot returns a valid raw JPEG decodable to the video dimensions.
            snap = await client.get("/api/cameras/front/snapshot")
            assert snap.status_code == 200
            assert snap.headers["content-type"] == "image/jpeg"
            assert snap.content.startswith(JPEG_SOI)
            assert snap.content.endswith(JPEG_EOI)
            rgb = decode_jpeg_rgb(snap.content)
            assert rgb.shape == (48, 64, 3)

            # Stop cleanly via endpoint.
            stop_resp = await client.post("/api/cameras/front/stop")
            assert stop_resp.status_code == 200
            assert stop_resp.json()["state"] == CameraState.STOPPED
            assert not manager[CameraId.FRONT].is_running

        await manager.shutdown()


async def test_stream_endpoint_and_graceful_shutdown(sample_video_path: Path) -> None:
    video_jpegs = load_video_jpegs(sample_video_path)
    front_url = "http://front-cam.local/video"
    transport = MockWebcamTransport({front_url: video_jpegs}, fps=120.0, loop=True)
    test_settings = Settings(FRONT_CAMERA_URL=front_url)

    async with httpx.AsyncClient(transport=transport) as http_client:
        manager = CameraManager(test_settings, http_client=http_client)
        app = create_app(settings=test_settings, camera_manager=manager)

        async with (
            app.router.lifespan_context(app),
            AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://test",
            ) as client,
        ):
            await client.post("/api/cameras/front/start")
            await _wait_until_streaming(client, "front", min_frames=2)

            # Exercise the live ASGI streaming endpoint directly to verify
            # incremental chunk delivery and graceful exit on shutdown.
            received_chunks: list[bytes] = []
            response_started = asyncio.Event()
            client_disconnected = asyncio.Event()

            scope = {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "GET",
                "scheme": "http",
                "path": "/api/cameras/front/stream",
                "raw_path": b"/api/cameras/front/stream",
                "query_string": b"",
                "headers": [],
                "client": ("127.0.0.1", 12345),
                "server": ("test", 80),
            }

            async def receive() -> dict[str, Any]:
                await client_disconnected.wait()
                return {"type": "http.disconnect"}

            async def send(message: MutableMapping[str, Any]) -> None:
                if message["type"] == "http.response.start":
                    assert message["status"] == 200
                    response_started.set()
                elif message["type"] == "http.response.body":
                    body = message.get("body", b"")
                    if body:
                        received_chunks.append(body)

            stream_task = asyncio.create_task(app(scope, receive, send))
            await asyncio.wait_for(response_started.wait(), timeout=2.0)

            # Wait until initial boundary + at least 3 MJPEG frame parts have streamed out.
            for _ in range(100):
                if len(received_chunks) >= 4:
                    break
                await asyncio.sleep(0.01)

            assert len(received_chunks) >= 4
            assert len(manager[CameraId.FRONT]._subscribers) == 1

            # Stopping the camera should gracefully terminate the open HTTP stream.
            await client.post("/api/cameras/front/stop")
            await asyncio.wait_for(stream_task, timeout=2.0)

            assert len(manager[CameraId.FRONT]._subscribers) == 0

            async def _chunks_iter() -> Any:
                for chunk in received_chunks:
                    yield chunk

            parsed_frames = [
                frame
                async for frame in iter_mjpeg_frames(_chunks_iter(), boundary=b"frame")
            ]
            assert len(parsed_frames) >= 3
            assert all(
                f.startswith(JPEG_SOI) and f.endswith(JPEG_EOI) for f in parsed_frames
            )

            # Restart before exiting lifespan to verify lifespan tears everything down.
            await client.post("/api/cameras/front/start")
            await _wait_until_streaming(client, "front", min_frames=1)

        # After lifespan exit, all workers must be cleanly stopped.
        assert not manager[CameraId.FRONT].is_running
        assert manager[CameraId.FRONT].status().state == CameraState.STOPPED
        assert len(manager[CameraId.FRONT]._subscribers) == 0


async def test_camera_config_endpoints_and_live_reconfigure(
    sample_video_path: Path,
) -> None:
    video_jpegs = load_video_jpegs(sample_video_path)
    cam1_url = "http://127.0.0.1:8081/video"
    cam2_url = "http://127.0.0.1:8082/video"

    transport = MockWebcamTransport(
        {cam1_url: video_jpegs, cam2_url: video_jpegs},
        fps=120.0,
        loop=True,
    )
    test_settings = Settings(
        FRONT_CAMERA_URL="http://192.168.1.15:8080/video",
        SIDE_CAMERA_URL="http://192.168.1.16:8080/video",
    )

    async with httpx.AsyncClient(transport=transport) as http_client:
        manager = CameraManager(test_settings, http_client=http_client)
        app = create_app(settings=test_settings, camera_manager=manager)

        async with (
            app.router.lifespan_context(app),
            AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            # Default configs parsed from Settings.
            all_cfg = await client.get("/api/cameras/config")
            assert all_cfg.status_code == 200
            assert all_cfg.json()["front"]["ip"] == "192.168.1.15"
            assert all_cfg.json()["front"]["port"] == 8080
            assert all_cfg.json()["front"]["target_fps"] is None

            # Validation rejects bad IPv4, port, and target_fps.
            assert (
                await client.put("/api/cameras/front/config", json={"ip": "999.1.1.1"})
            ).status_code == 422
            assert (
                await client.put(
                    "/api/cameras/front/config",
                    json={"ip": "127.0.0.1", "port": 70000},
                )
            ).status_code == 422
            assert (
                await client.put(
                    "/api/cameras/front/config",
                    json={"ip": "127.0.0.1", "target_fps": 0},
                )
            ).status_code == 422

            # Configure front camera with auto_start=false (saves without starting).
            cfg_resp = await client.put(
                "/api/cameras/front/config",
                params={"auto_start": "false"},
                json={"ip": "127.0.0.1", "port": 8081, "target_fps": 30},
            )
            assert cfg_resp.status_code == 200
            assert cfg_resp.json() == {
                "camera_id": "front",
                "ip": "127.0.0.1",
                "port": 8081,
                "url": cam1_url,
                "target_fps": 30.0,
            }
            assert (await client.get("/api/cameras/status")).json()["front"][
                "state"
            ] == CameraState.STOPPED

            # Default auto_start=true starts the camera automatically.
            auto_resp = await client.put(
                "/api/cameras/front/config",
                json={"ip": "127.0.0.1", "port": 8081, "target_fps": 30},
            )
            assert auto_resp.status_code == 200
            await _wait_until_streaming(client, "front", min_frames=2)
            requests_before_fps_change = transport.request_count

            # Updating only target_fps while running does NOT reconnect.
            fps_resp = await client.put(
                "/api/cameras/front/config",
                json={"ip": "127.0.0.1", "port": 8081, "target_fps": 15},
            )
            assert fps_resp.status_code == 200
            assert fps_resp.json()["target_fps"] == 15.0
            assert transport.request_count == requests_before_fps_change

            # Updating port while running gracefully reconnects to the new endpoint.
            reconf_resp = await client.put(
                "/api/cameras/front/config",
                json={"ip": "127.0.0.1", "port": 8082, "target_fps": None},
            )
            assert reconf_resp.status_code == 200
            assert reconf_resp.json()["url"] == cam2_url

            await _wait_until_streaming(client, "front", min_frames=3)
            assert transport.request_count > requests_before_fps_change
            assert (await client.get("/api/cameras/config")).json()["front"][
                "url"
            ] == cam2_url
