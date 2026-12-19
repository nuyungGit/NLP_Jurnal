"""
config/settings.py
==================
Manajemen konfigurasi terpusat aplikasi menggunakan Pydantic Settings.
Membaca environment variable dari file .env secara otomatis.
"""

from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    """
    Konfigurasi sentral untuk Modul Ekstraksi Metadata Publikasi UIM.
    """
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # Identitas Aplikasi
    app_name: str = Field(default="UIM Publication Harvester", alias="APP_NAME")
    app_env: str = Field(default="development", alias="APP_ENV")
    app_debug: bool = Field(default=True, alias="APP_DEBUG")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # Target Web Utama Laravel UIM
    laravel_api_base_url: str = Field(default="http://localhost:8000", alias="LARAVEL_API_BASE_URL")
    laravel_import_endpoint: str = Field(default="/api/crawling/import", alias="LARAVEL_IMPORT_ENDPOINT")
    laravel_api_token: str = Field(default="mock_secret_token_uim_2026", alias="LARAVEL_API_TOKEN")
    laravel_request_timeout_sec: int = Field(default=30, alias="LARAVEL_REQUEST_TIMEOUT_SEC")
    laravel_retry_attempts: int = Field(default=3, alias="LARAVEL_RETRY_ATTEMPTS")

    # Harvester Eksternal (Crossref, OpenAlex, DOAJ)
    harvester_user_agent: str = Field(
        default="CrawlingBot-UIM/1.0 (mailto:perpustakaan@uim.ac.id)",
        alias="HARVESTER_USER_AGENT"
    )
    harvester_mailto: str = Field(default="perpustakaan@uim.ac.id", alias="HARVESTER_MAILTO")
    harvester_default_query: str = Field(default="Universitas Islam Madura", alias="HARVESTER_DEFAULT_QUERY")
    harvester_default_year: int = Field(default=2026, alias="HARVESTER_DEFAULT_YEAR")
    harvester_batch_size: int = Field(default=50, alias="HARVESTER_BATCH_SIZE")
    harvester_rate_limit_rps: int = Field(default=5, alias="HARVESTER_RATE_LIMIT_RPS")
    harvester_max_records_per_run: int = Field(default=500, alias="HARVESTER_MAX_RECORDS_PER_RUN")

    # Deduplikasi & NLP
    dedup_fuzzy_threshold: int = Field(default=88, alias="DEDUP_FUZZY_THRESHOLD")
    spacy_model_name: str = Field(default="id_core_news_sm", alias="SPACY_MODEL_NAME")

    # Scheduler
    scheduler_enabled: bool = Field(default=False, alias="SCHEDULER_ENABLED")
    scheduler_cron: str = Field(default="0 0 * * 0", alias="SCHEDULER_CRON")

    # Mock Server
    mock_server_host: str = Field(default="127.0.0.1", alias="MOCK_SERVER_HOST")
    mock_server_port: int = Field(default=8000, alias="MOCK_SERVER_PORT")

    @property
    def laravel_full_import_url(self) -> str:
        base = self.laravel_api_base_url.rstrip("/")
        endpoint = self.laravel_import_endpoint.lstrip("/")
        return f"{base}/{endpoint}"


# Singleton instance konfigurasi aplikasi
settings = AppSettings()

