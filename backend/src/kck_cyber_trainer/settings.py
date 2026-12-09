from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    FRONT_CAMERA_URL: str = "http://192.168.1.15:8080/video"
    SIDE_CAMERA_URL: str = "http://192.168.1.16:8080/video"
    MAX_SYNC_DIFF_MS: float = 100.0

    class Config:
        env_file = ".env"


settings = Settings()
