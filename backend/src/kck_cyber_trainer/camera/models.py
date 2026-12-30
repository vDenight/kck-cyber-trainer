from dataclasses import dataclass
from enum import StrEnum
from ipaddress import IPv4Address

from pydantic import BaseModel, Field


class CameraId(StrEnum):
    FRONT = "front"
    SIDE = "side"


class CameraState(StrEnum):
    STOPPED = "stopped"
    CONNECTING = "connecting"
    STREAMING = "streaming"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class RawFrame:
    camera_id: CameraId
    jpeg_bytes: bytes
    timestamp_ms: float
    seq: int


class CameraConfigInput(BaseModel):
    ip: IPv4Address
    port: int = Field(default=8080, ge=1, le=65535)
    target_fps: float | None = Field(default=None, gt=0.0, le=120.0)


class CameraConfig(BaseModel):
    camera_id: CameraId
    ip: str
    port: int
    url: str
    target_fps: float | None


class CameraStatus(BaseModel):
    camera_id: CameraId
    url: str
    state: CameraState
    fps: float
    frames_received: int
    last_error: str | None
