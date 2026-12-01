from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ilmu_api_key: str = ""
    ilmu_base_url: str = "https://api.ilmu.ai/v1"
    ilmu_model: str = "ilmu-mini-v3.3"
    ilmu_vision_model: str = "ilmu-mini-v3.3"
    ilmu_ocr_fallback_model: str = "ilmu-vision-v1.3"
    ilmu_timeout_seconds: float = 60
    database_url: str = "sqlite:///./kiraje.db"
    data_dir: str = "."
    frontend_url: str = ""  # comma-separated origins
    receipt_mode: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""

    @property
    def cors_origins(self) -> list[str]:
        extra = [o.strip().rstrip("/") for o in self.frontend_url.split(",") if o.strip()]
        return ["http://localhost:3000", *extra]


settings = Settings()
