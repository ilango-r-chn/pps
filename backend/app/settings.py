"""Application settings from environment / .env (spec §14)."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Identity
    auth_mode: Literal["dev"] = "dev"
    users_file: str = "/config/users.yaml"

    # Stores
    database_url: str = "postgresql+psycopg://rfpw:rfpw@db:5432/rfpw"
    celery_broker_url: str = "redis://valkey:6379/0"
    valkey_url: str = "redis://valkey:6379/1"
    storage_dir: str = "/data/storage"

    # Search
    opensearch_url: str = "http://opensearch:9200"
    opensearch_index_prefix: str = "rfpw"
    embedding_dim: int = 1024
    outbox_batch_size: int = 64
    outbox_max_attempts: int = 10
    reconcile_interval_min: int = 60
    search_candidates: int = 50
    rerank_top: int = 30
    search_top_k: int = 10
    rrf_k: int = 60

    # AI
    models_file: str = "/config/models.yaml"
    embed_role: str = "all"               # "query" in processes that only embed queries (API, llm worker)
    model_profile: str = "laptop"

    # Uploads and documents
    upload_max_file_mb: int = 50
    case_study_max_file_mb: int = 100
    zip_max_mb: int = 1024
    zip_max_files: int = 500
    low_text_chars_per_page: int = 100
    no_text_chars_per_page: int = 10
    chunk_target_tokens: int = 500
    chunk_max_tokens: int = 800
    convert_timeout_s: int = 120          # LibreOffice per file (design.md §10)
    docling_artifacts_path: str = "/data/docling-models"
    docling_page_batch: int = 20          # pages per Docling call: bounds memory on long RFPs
    docling_threads: int = 4
    rfp_max_pages_hint: int = 300         # NFR-2 sizing target (not a hard limit)

    # Q&A
    qa_suggest_max: int = 10
    qa_dup_high: float = 0.88
    qa_dup_low: float = 0.75
    citation_match_min: int = 85

    # Extraction (spec §7): per-call context cap and map batches per group, sized for the laptop model
    extract_call_tokens: int = 8000
    extract_max_batches: int = 2

    # Matching
    match_top_n: int = 15
    match_cover_threshold: float = 0.5
    match_weight_coverage: float = 0.5
    match_weight_strength: float = 0.3
    match_weight_metadata: float = 0.2
    match_rewrite: bool | None = None  # None → profile default (off on laptop)

    job_poll_seconds: int = 3
    seed_dir: str = "/config/seed"

    @property
    def search_pipeline(self) -> str:
        return f"{self.opensearch_index_prefix}-hybrid-rrf"

    def alias(self, kind: Literal["chunks", "questions"]) -> str:
        return f"{self.opensearch_index_prefix}-{kind}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
