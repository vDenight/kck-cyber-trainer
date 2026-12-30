import asyncio

import cv2
import numpy as np
from numpy.typing import NDArray


def decode_jpeg_rgb(jpeg_bytes: bytes) -> NDArray[np.uint8]:
    """Decode raw JPEG bytes into an RGB uint8 NumPy array (e.g. for MediaPipe)."""
    buffer = np.frombuffer(jpeg_bytes, dtype=np.uint8)
    bgr = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if bgr is None:
        raise ValueError("Failed to decode JPEG payload")
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    return np.asarray(rgb, dtype=np.uint8)


async def decode_jpeg_rgb_async(jpeg_bytes: bytes) -> NDArray[np.uint8]:
    """Offload CPU-bound JPEG decoding to a worker thread."""
    return await asyncio.to_thread(decode_jpeg_rgb, jpeg_bytes)
