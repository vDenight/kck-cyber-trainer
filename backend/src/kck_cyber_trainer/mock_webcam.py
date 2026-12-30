import argparse
import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path

import cv2
import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Response, status
from fastapi.responses import StreamingResponse

_BOUNDARY = b"frame"


def load_video_jpegs(video_path: Path) -> list[bytes]:
    """Decode frames from a prerecorded video file and encode them as JPEGs."""
    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise FileNotFoundError(f"Could not open video file: {video_path}")

    frames: list[bytes] = []
    try:
        while True:
            ok, bgr = capture.read()
            if not ok:
                break
            encoded_ok, buf = cv2.imencode(".jpg", bgr)
            if encoded_ok:
                frames.append(buf.tobytes())
    finally:
        capture.release()

    if not frames:
        raise ValueError(f"No readable frames found in video: {video_path}")
    return frames


def format_mjpeg_part(jpeg_bytes: bytes) -> bytes:
    header = (
        b"--"
        + _BOUNDARY
        + b"\r\nContent-Type: image/jpeg\r\n"
        + f"Content-Length: {len(jpeg_bytes)}\r\n\r\n".encode("ascii")
    )
    return header + jpeg_bytes + b"\r\n"


async def iter_mock_mjpeg_chunks(
    frames: Sequence[bytes],
    *,
    fps: float = 30.0,
    loop: bool = True,
    stop_event: asyncio.Event | None = None,
) -> AsyncIterator[bytes]:
    """Yield multipart MJPEG chunks from an in-memory sequence of JPEG frames."""
    if not frames:
        return
    interval = 1.0 / fps if fps > 0 else 0.0

    while True:
        for jpeg in frames:
            if stop_event is not None and stop_event.is_set():
                return
            yield format_mjpeg_part(jpeg)
            if interval > 0:
                if stop_event is None:
                    await asyncio.sleep(interval)
                else:
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=interval)
                        return
                    except TimeoutError:
                        pass
        if not loop:
            break

    yield b"--" + _BOUNDARY + b"--\r\n"


class _AsyncGeneratorByteStream(httpx.AsyncByteStream):
    def __init__(self, iterator: AsyncIterator[bytes]) -> None:
        self._iterator = iterator

    async def __aiter__(self) -> AsyncIterator[bytes]:
        async for chunk in self._iterator:
            yield chunk

    async def aclose(self) -> None:
        aclose = getattr(self._iterator, "aclose", None)
        if callable(aclose):
            await aclose()


class MockWebcamTransport(httpx.AsyncBaseTransport):
    """In-process streaming httpx transport mimicking an Android IP Webcam server."""

    def __init__(
        self,
        frames_by_url: dict[str, Sequence[bytes]],
        *,
        fps: float = 60.0,
        loop: bool = True,
    ) -> None:
        self._frames_by_url = frames_by_url
        self._fps = fps
        self._loop = loop
        self._stop_event = asyncio.Event()
        self.request_count = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.request_count += 1
        frames = self._frames_by_url.get(str(request.url))
        if frames is None:
            return httpx.Response(
                status_code=404, request=request, content=b"Not Found"
            )

        if request.url.path.endswith("/shot.jpg"):
            return httpx.Response(
                status_code=200,
                request=request,
                headers={"Content-Type": "image/jpeg"},
                content=frames[0],
            )

        stream = _AsyncGeneratorByteStream(
            iter_mock_mjpeg_chunks(
                frames,
                fps=self._fps,
                loop=self._loop,
                stop_event=self._stop_event,
            )
        )
        return httpx.Response(
            status_code=200,
            request=request,
            headers={
                "Content-Type": f"multipart/x-mixed-replace; boundary={_BOUNDARY.decode('ascii')}",
            },
            stream=stream,
        )

    async def aclose(self) -> None:
        self._stop_event.set()


def create_mock_webcam_app(
    frames_or_video: Sequence[bytes] | Path,
    *,
    fps: float = 30.0,
    loop: bool = True,
) -> FastAPI:
    """Create a standalone FastAPI app mimicking IP Webcam's /video and /shot.jpg endpoints."""
    frames = (
        load_video_jpegs(frames_or_video)
        if isinstance(frames_or_video, Path)
        else list(frames_or_video)
    )
    if not frames:
        raise ValueError("Mock webcam requires at least one JPEG frame")

    shutdown_event = asyncio.Event()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        try:
            yield
        finally:
            shutdown_event.set()

    mock_app = FastAPI(title="Mock IP Webcam", lifespan=lifespan)

    @mock_app.get("/shot.jpg")
    async def shot() -> Response:
        if shutdown_event.is_set():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Mock webcam shutting down",
            )
        return Response(content=frames[0], media_type="image/jpeg")

    @mock_app.get("/video")
    async def video() -> StreamingResponse:
        async def generate() -> AsyncIterator[bytes]:
            async for chunk in iter_mock_mjpeg_chunks(
                frames,
                fps=fps,
                loop=loop,
                stop_event=shutdown_event,
            ):
                yield chunk

        return StreamingResponse(
            generate(),
            media_type=f"multipart/x-mixed-replace; boundary={_BOUNDARY.decode('ascii')}",
            headers={"Cache-Control": "no-cache, no-store"},
        )

    return mock_app


def _cli() -> None:
    parser = argparse.ArgumentParser(
        description="Run a mock IP Webcam HTTP MJPEG server from a prerecorded video.",
    )
    parser.add_argument(
        "--video", type=Path, required=True, help="Path to prerecorded video file"
    )
    parser.add_argument(
        "--host", default="127.0.0.1", help="Host to bind (default: 127.0.0.1)"
    )
    parser.add_argument(
        "--port", type=int, default=8081, help="Port to bind (default: 8081)"
    )
    parser.add_argument(
        "--fps", type=float, default=30.0, help="Target stream FPS (default: 30)"
    )
    parser.add_argument(
        "--no-loop", action="store_true", help="Stop after one playthrough"
    )
    args = parser.parse_args()

    mock_app = create_mock_webcam_app(args.video, fps=args.fps, loop=not args.no_loop)
    uvicorn.run(mock_app, host=args.host, port=args.port, timeout_graceful_shutdown=3)


if __name__ == "__main__":
    _cli()
