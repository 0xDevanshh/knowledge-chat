from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    # Smaller, faster model for the short classification calls (query
    # refinement, FAQ relevance, KB confidence). The answer itself and
    # chitchat/follow-up replies keep groq_model.
    groq_fast_model: str = "openai/gpt-oss-20b"
    # gpt-oss models reason before answering; "low" keeps that short. Ignored
    # for models without reasoning; empty string sends nothing.
    llm_reasoning_effort: str = "low"
    # Cap on generated tokens per call (reasoning tokens count toward it).
    llm_max_tokens: int = 2048
    # Retries the Groq client makes itself (it also waits out rate limits);
    # kept low so a rate-limited request fails fast with a clear 503.
    llm_max_retries: int = 1

    # +psycopg2 matches the driver in requirements.txt (a bare postgresql:// makes
    # SQLAlchemy 2.1 look for psycopg 3, which isn't installed).
    database_url: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/knowledge_chat"

    chroma_persist_dir: str = "./chroma_data"

    faq_data_dir: str = "./faq"
    kb_data_dir: str = "./knowledgebase"
    faq_collection_name: str = "faqs"
    kb_collection_name: str = "knowledge_base"

    # Semantic answer cache (app/services/cache/semantic_cache.py).
    semantic_cache_enabled: bool = True
    cache_collection_name: str = "semantic_cache"
    # Max cosine distance for a cache hit (0.10 = similarity >= 0.90). Distance
    # alone can't tell "before/after a workout" apart from a re-wording, so a
    # contrast-word guard runs on top of it; see the module docstring.
    cache_distance_threshold: float = 0.10
    cache_ttl_seconds: int = 604_800  # 7 days

    # Registers the /api/knowledge-base/* management router (see app/main.py).
    # Off by default: the router is unauthenticated.
    enable_kb_manager: bool = False

    # Knowledge-base upload limit. Centralized here (rather than a literal in
    # the upload route) so it can be tuned via env without touching code.
    kb_max_upload_mb: int = 10

    faq_top_k: int = 3
    kb_top_k: int = 4
    # Cosine distance thresholds (lower = stricter match). Loosened by
    # retry_loosen_factor on the second attempt of each layer.
    faq_distance_threshold: float = 0.35
    # A FAQ question this close (and passing the cache's contrast-word guard)
    # is answered with its stored answer directly: no relevance check and no
    # synthesis call. 0 disables.
    faq_direct_answer_distance: float = 0.15
    kb_distance_threshold: float = 0.45
    retry_loosen_factor: float = 1.4
    max_layer_attempts: int = 2

    confidence_threshold: float = 0.6
    confidence_retrieval_weight: float = 0.4

    # Number of consecutive low-confidence/not-found turns for which we offer
    # follow-up questions instead of escalating. Once this many consecutive
    # unsuccessful turns have occurred, the next unsuccessful turn escalates.
    max_followup_attempts: int = 1

    support_email: str = "support@example.com"
    support_phone: str = "+1-555-0100-000"

    frontend_origin: str = "http://localhost:3000"


settings = Settings()
