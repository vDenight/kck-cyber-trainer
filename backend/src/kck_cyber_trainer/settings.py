from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    FRONT_CAMERA_URL: str = "http://10.215.222.101:8080/video"
    SIDE_CAMERA_URL: str = "http://192.168.1.16:8080/video"
    MAX_SYNC_DIFF_MS: float = 100.0

    CAMERA_STREAM_PATH: str = "/video"
    CAMERA_TIMEOUT_S: float = 5.0
    CAMERA_RECONNECT_BASE_DELAY_S: float = 1.0
    CAMERA_RECONNECT_MAX_DELAY_S: float = 10.0
    CAMERA_MAX_FRAME_BYTES: int = 5 * 1024 * 1024
    CAMERA_SHUTDOWN_TIMEOUT_S: float = 5.0
    CAMERA_FPS_WINDOW_SIZE: int = 30

    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()
