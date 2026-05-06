from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # App security
    app_api_token: str = ""
    max_upload_size_mb: int = 20
    ingest_worker_count: int = 1
    ingest_queue_maxsize: int = 100
    rag_query_rewrite_enabled: bool = True
    rag_query_rewrite_max_queries: int = 3
    rag_rerank_enabled: bool = True
    rag_rerank_model: str = "heuristic"
    rag_rerank_top_n: int = 8
    rag_trace_enabled: bool = True

    # LLM
    llm_provider: str = "dashscope"
    llm_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    llm_api_key: str = ""
    llm_model: str = "qwen-plus"
    llm_embedding_model: str = "local"  # 千问兼容模式无 embedding API, 走本地模型

    # Neo4j
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "password"

    # Chroma
    chroma_host: str = "localhost"
    chroma_port: int = 8001
    chroma_persist_dir: str = "./data/chroma"

    # SQLite
    db_path: str = "./data/fire_explosion_kb.db"

    # Chunking
    chunk_size: int = 512
    chunk_overlap: int = 64
    chunk_size_v2: int = 1000
    chunk_overlap_v2: int = 150
    book_chunk_size: int = 1400
    book_chunk_overlap: int = 220
    book_skip_graph_extraction: bool = True

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = True

    # CORS
    cors_allow_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    cors_allow_credentials: bool = False

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    @property
    def cors_origins(self) -> list[str]:
        origins = [origin.strip() for origin in self.cors_allow_origins.split(",") if origin.strip()]
        return origins or ["http://localhost:5173", "http://127.0.0.1:5173"]

    @property
    def auth_enabled(self) -> bool:
        return bool(self.app_api_token.strip())

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def security_warnings(self) -> list[str]:
        warnings: list[str] = []
        if not self.auth_enabled:
            warnings.append("未配置 APP_API_TOKEN，除健康检查外的 API 鉴权未启用")
        if self.debug:
            warnings.append("DEBUG=true 仅建议用于本地开发环境")
        if self.neo4j_password.strip() in {"", "password", "neo4j"}:
            warnings.append("Neo4j 密码仍是空值或常见默认值")
        if "*" in self.cors_origins:
            warnings.append("CORS 允许任意来源，请在部署前收紧")
        if self.max_upload_size_mb <= 0:
            warnings.append("MAX_UPLOAD_SIZE_MB 配置无效，应大于 0")
        return warnings


settings = Settings()
