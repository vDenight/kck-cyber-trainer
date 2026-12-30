from collections.abc import AsyncIterator

import pytest

from kck_cyber_trainer.camera.mjpeg import (
    JPEG_EOI,
    JPEG_SOI,
    MjpegStreamError,
    extract_boundary,
    iter_mjpeg_frames,
)


def _fake_jpeg(tag: bytes) -> bytes:
    return JPEG_SOI + b"\x00\x01" + tag + b"\x02\x03" + JPEG_EOI


def _mjpeg_part(
    jpeg: bytes,
    *,
    boundary: bytes = b"frame",
    include_content_length: bool = True,
) -> bytes:
    header = b"--" + boundary + b"\r\nContent-Type: image/jpeg\r\n"
    if include_content_length:
        header += f"Content-Length: {len(jpeg)}\r\n".encode("ascii")
    return header + b"\r\n" + jpeg + b"\r\n"


async def _chunked(data: bytes, chunk_size: int) -> AsyncIterator[bytes]:
    for idx in range(0, len(data), chunk_size):
        yield data[idx : idx + chunk_size]


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("multipart/x-mixed-replace; boundary=frame", b"frame"),
        (
            'multipart/x-mixed-replace; boundary="Ba4oTvQMY8ew04N8dcnM"',
            b"Ba4oTvQMY8ew04N8dcnM",
        ),
        (
            "multipart/x-mixed-replace; boundary=--Ba4oTvQMY8ew04N8dcnM",
            b"--Ba4oTvQMY8ew04N8dcnM",
        ),
        (
            "MULTIPART/X-MIXED-REPLACE; BOUNDARY=my_boundary; charset=utf-8",
            b"my_boundary",
        ),
        ("image/jpeg", None),
        (None, None),
    ],
)
def test_extract_boundary(header: str | None, expected: bytes | None) -> None:
    assert extract_boundary(header) == expected


@pytest.mark.parametrize("chunk_size", [1, 3, 17, 1024])
async def test_iter_mjpeg_frames_with_content_length(chunk_size: int) -> None:
    frame1 = _fake_jpeg(b"frame-one")
    frame2 = _fake_jpeg(b"frame-two")
    payload = _mjpeg_part(frame1) + _mjpeg_part(frame2) + b"--frame--\r\n"

    received = [
        frame
        async for frame in iter_mjpeg_frames(
            _chunked(payload, chunk_size), boundary=b"frame"
        )
    ]
    assert received == [frame1, frame2]


@pytest.mark.parametrize("chunk_size", [1, 5, 64])
async def test_iter_mjpeg_frames_without_content_length_and_ip_webcam_boundary(
    chunk_size: int,
) -> None:
    frame1 = _fake_jpeg(b"alpha")
    frame2 = _fake_jpeg(b"beta")
    # Android IP Webcam often sends boundary=--Ba4o... in header and --Ba4o... in body.
    payload = _mjpeg_part(
        frame1, boundary=b"Ba4o", include_content_length=False
    ) + _mjpeg_part(frame2, boundary=b"Ba4o", include_content_length=False)

    received = [
        frame
        async for frame in iter_mjpeg_frames(
            _chunked(payload, chunk_size), boundary=b"--Ba4o"
        )
    ]
    assert received == [frame1, frame2]


async def test_iter_mjpeg_frames_fallback_without_boundary() -> None:
    frame1 = _fake_jpeg(b"raw-1")
    frame2 = _fake_jpeg(b"raw-2")
    payload = b"junk" + frame1 + b"morejunk" + frame2

    received = [
        frame async for frame in iter_mjpeg_frames(_chunked(payload, 4), boundary=None)
    ]
    assert received == [frame1, frame2]


async def test_iter_mjpeg_frames_enforces_max_frame_size() -> None:
    oversized = _fake_jpeg(b"x" * 200)
    payload = _mjpeg_part(oversized, include_content_length=False)

    with pytest.raises(MjpegStreamError):
        _ = [
            frame
            async for frame in iter_mjpeg_frames(
                _chunked(payload, 32),
                boundary=b"frame",
                max_frame_size=64,
            )
        ]


async def test_iter_mjpeg_frames_skips_truncated_frame_without_eoi() -> None:
    truncated = JPEG_SOI + b"\x00\x01truncated-no-eoi"
    valid = _fake_jpeg(b"good-frame")
    payload = _mjpeg_part(truncated) + _mjpeg_part(valid) + b"--frame--\r\n"

    received = [
        frame
        async for frame in iter_mjpeg_frames(_chunked(payload, 16), boundary=b"frame")
    ]
    assert received == [valid]
