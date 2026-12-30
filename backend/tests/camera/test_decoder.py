import cv2
import numpy as np
import pytest

from kck_cyber_trainer.camera.decoder import decode_jpeg_rgb, decode_jpeg_rgb_async


async def test_decode_jpeg_rgb() -> None:
    # OpenCV encodes BGR (0, 0, 255) = pure red -> RGB should be (~255, ~0, ~0).
    img = np.zeros((30, 40, 3), dtype=np.uint8)
    img[:, :] = (0, 0, 255)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    red_jpeg = buf.tobytes()

    rgb_sync = decode_jpeg_rgb(red_jpeg)
    rgb_async = await decode_jpeg_rgb_async(red_jpeg)

    assert rgb_sync.shape == (30, 40, 3)
    assert np.array_equal(rgb_sync, rgb_async)
    assert int(rgb_sync[15, 20, 0]) > 200
    assert int(rgb_sync[15, 20, 2]) < 50

    with pytest.raises(ValueError, match="Failed to decode JPEG"):
        decode_jpeg_rgb(b"not-a-jpeg")
