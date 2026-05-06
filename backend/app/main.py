from contextlib import asynccontextmanager
import logging

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import document, evaluation, qa, knowledge_graph, search, transcript, agent
from app.api.security import require_api_token
from app.api.dependencies import get_document_service, get_document_store, get_evaluation_store, get_qa_history_store, get_task_queue, get_transcript_store, get_vector_store
from app.config import settings
from app.services.rag_evaluation_service import DEFAULT_EVAL_CASES

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    store = get_document_store()
    await store.init()
    evaluation_store = get_evaluation_store()
    await evaluation_store.init(DEFAULT_EVAL_CASES)
    qa_history_store = get_qa_history_store()
    await qa_history_store.init()
    transcript_store = get_transcript_store()
    await transcript_store.init()
    task_queue = get_task_queue()
    document_service = get_document_service()
    await task_queue.start(document_service.run_ingest_task, recover=True)
    for warning in settings.security_warnings:
        logger.warning("安全配置提示: %s", warning)
    try:
        yield
    finally:
        await task_queue.stop()
        vector_store = get_vector_store()
        close = getattr(vector_store, "close", None)
        if close:
            await close()


app = FastAPI(
    title="涉火涉爆案件知识库问答系统",
    description="RAG + Knowledge Graph Q&A System",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=settings.cors_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(document.router, prefix="/api/v1", tags=["Documents"], dependencies=[Depends(require_api_token)])
app.include_router(qa.router, prefix="/api/v1", tags=["Q&A"], dependencies=[Depends(require_api_token)])
app.include_router(agent.router, prefix="/api/v1", tags=["Agent"], dependencies=[Depends(require_api_token)])
app.include_router(knowledge_graph.router, prefix="/api/v1", tags=["Knowledge Graph"], dependencies=[Depends(require_api_token)])
app.include_router(search.router, prefix="/api/v1", tags=["Search"], dependencies=[Depends(require_api_token)])
app.include_router(evaluation.router, prefix="/api/v1", tags=["Evaluation"], dependencies=[Depends(require_api_token)])
app.include_router(transcript.router, prefix="/api/v1", tags=["Transcript Compare"], dependencies=[Depends(require_api_token)])


@app.get("/api/v1/health")
async def health_check():
    return {"status": "ok", "version": "0.1.0"}


@app.get("/api/v1/config", dependencies=[Depends(require_api_token)])
async def get_config():
    """返回非敏感的运行时配置（供前端显示）"""
    return {
        "llm": {
            "provider": settings.llm_provider,
            "base_url": settings.llm_base_url,
            "model": settings.llm_model,
            "embedding_model": settings.llm_embedding_model,
        },
        "neo4j": {
            "uri": settings.neo4j_uri,
        },
        "chroma": {
            "host": settings.chroma_host,
            "port": settings.chroma_port,
            "persist_dir": settings.chroma_persist_dir,
        },
        "chunking": {
            "chunk_size": settings.chunk_size_v2,
            "overlap": settings.chunk_overlap_v2,
        },
        "server": {
            "port": settings.port,
            "debug": settings.debug,
        },
        "tasks": {
            "ingest_worker_count": settings.ingest_worker_count,
            "ingest_queue_maxsize": settings.ingest_queue_maxsize,
        },
        "rag": {
            "query_rewrite_enabled": settings.rag_query_rewrite_enabled,
            "query_rewrite_max_queries": settings.rag_query_rewrite_max_queries,
            "rerank_enabled": settings.rag_rerank_enabled,
            "rerank_model": settings.rag_rerank_model,
            "rerank_top_n": settings.rag_rerank_top_n,
            "trace_enabled": settings.rag_trace_enabled,
        },
        "security": {
            "auth_enabled": settings.auth_enabled,
            "max_upload_size_mb": settings.max_upload_size_mb,
            "warnings": settings.security_warnings,
        },
    }
