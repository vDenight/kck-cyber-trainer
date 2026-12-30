import re
from collections.abc import AsyncIterator

JPEG_SOI = b"\xff\xd8"
JPEG_EOI = b"\xff\xd9"

_BOUNDARY_RE = re.compile(r'boundary=(?:"([^"]+)"|([^;\s]+))', re.IGNORECASE)
_CONTENT_LENGTH_RE = re.compile(rb"content-length\s*:\s*(\d+)", re.IGNORECASE)


class MjpegStreamError(ValueError):
    """Raised when an incoming MJPEG byte stream is malformed or exceeds limits."""


def extract_boundary(content_type: str | None) -> bytes | None:
    """Extract the multipart boundary token from an HTTP Content-Type header."""
    if not content_type:
        return None
    match = _BOUNDARY_RE.search(content_type)
    if not match:
        return None
    token = (match.group(1) or match.group(2) or "").strip()
    if not token:
        return None
    return token.encode("ascii", errors="ignore") or None


def _find_header_end(buf: bytearray, start: int) -> tuple[int, int] | None:
    crlf_idx = buf.find(b"\r\n\r\n", start)
    lf_idx = buf.find(b"\n\n", start)
    if crlf_idx != -1 and (lf_idx == -1 or crlf_idx < lf_idx):
        return crlf_idx, crlf_idx + 4
    if lf_idx != -1:
        return lf_idx, lf_idx + 2
    return None


def _parse_content_length(headers: bytes) -> int | None:
    match = _CONTENT_LENGTH_RE.search(headers)
    if not match:
        return None
    return int(match.group(1))


def _extract_jpeg_slice(data: bytes | bytearray) -> bytes | None:
    soi = data.find(JPEG_SOI)
    if soi == -1:
        return None
    eoi = data.rfind(JPEG_EOI, soi + 2)
    if eoi == -1:
        return None
    return bytes(data[soi : eoi + 2])


async def _iter_multipart_frames(
    chunks: AsyncIterator[bytes],
    boundary: bytes,
    max_frame_size: int,
) -> AsyncIterator[bytes]:
    stripped = boundary.lstrip(b"-")
    if not stripped:
        raise MjpegStreamError("Multipart boundary is empty")
    marker = b"--" + stripped
    marker_len = len(marker)
    buf = bytearray()

    async for chunk in chunks:
        if not chunk:
            continue
        buf.extend(chunk)

        while True:
            marker_idx = buf.find(marker)
            if marker_idx == -1:
                if len(buf) > max_frame_size:
                    raise MjpegStreamError(
                        "Stream exceeded max frame size before boundary"
                    )
                if len(buf) > marker_len:
                    del buf[: len(buf) - marker_len]
                break

            if marker_idx > 0:
                del buf[:marker_idx]

            if len(buf) < marker_len + 2:
                break
            if buf[marker_len : marker_len + 2] == b"--":
                return

            header_span = _find_header_end(buf, marker_len)
            if header_span is None:
                if len(buf) > max_frame_size:
                    raise MjpegStreamError("Multipart headers exceeded max frame size")
                break

            header_end, body_start = header_span
            content_length = _parse_content_length(bytes(buf[marker_len:header_end]))

            if content_length is not None:
                if content_length <= 0 or content_length > max_frame_size:
                    raise MjpegStreamError(f"Invalid Content-Length: {content_length}")
                frame_end = body_start + content_length
                if len(buf) < frame_end:
                    break
                payload = bytes(buf[body_start:frame_end])
                del buf[:frame_end]
                trimmed = payload.rstrip(b"\x00\r\n")
                if trimmed.startswith(JPEG_SOI) and trimmed.endswith(JPEG_EOI):
                    yield trimmed
                continue

            next_marker = buf.find(marker, body_start)
            if next_marker == -1:
                if len(buf) - body_start > max_frame_size:
                    raise MjpegStreamError("MJPEG frame exceeded max frame size")
                break

            part = buf[body_start:next_marker]
            del buf[:next_marker]
            frame = _extract_jpeg_slice(part)
            if frame is not None:
                yield frame

    # Flush a final frame if the stream closed cleanly without a trailing boundary.
    marker_idx = buf.find(marker)
    if marker_idx != -1:
        header_span = _find_header_end(buf, marker_idx + marker_len)
        if header_span is not None:
            _, body_start = header_span
            frame = _extract_jpeg_slice(buf[body_start:])
            if frame is not None:
                yield frame


async def _iter_jpeg_marker_frames(
    chunks: AsyncIterator[bytes],
    max_frame_size: int,
) -> AsyncIterator[bytes]:
    buf = bytearray()

    async for chunk in chunks:
        if not chunk:
            continue
        buf.extend(chunk)

        while True:
            soi = buf.find(JPEG_SOI)
            if soi == -1:
                if len(buf) > max_frame_size:
                    raise MjpegStreamError(
                        "Stream exceeded max frame size before JPEG SOI"
                    )
                if len(buf) > 1:
                    del buf[:-1]
                break

            if soi > 0:
                del buf[:soi]

            eoi = buf.find(JPEG_EOI, 2)
            if eoi == -1:
                if len(buf) > max_frame_size:
                    raise MjpegStreamError("JPEG frame exceeded max frame size")
                break

            frame = bytes(buf[: eoi + 2])
            del buf[: eoi + 2]
            yield frame


async def iter_mjpeg_frames(
    chunks: AsyncIterator[bytes],
    *,
    boundary: bytes | None = None,
    max_frame_size: int = 5 * 1024 * 1024,
) -> AsyncIterator[bytes]:
    """Parse complete JPEG frames from an async byte stream without decoding pixels."""
    if boundary is not None:
        async for frame in _iter_multipart_frames(chunks, boundary, max_frame_size):
            yield frame
        return

    async for frame in _iter_jpeg_marker_frames(chunks, max_frame_size):
        yield frame
