from functools import lru_cache

from app.config import settings
from app.core.vector_store import ChromaVectorStore
from app.core.graph_store import Neo4jGraphStore
from app.core.llm_client import OpenAILLMClient
from app.core.document_store import DocumentStore
from app.core.evaluation_store import EvaluationStore
from app.core.qa_history_store import QAHistoryStore
from app.core.transcript_store import TranscriptStore

from app.services.parser_service import ParserService
from app.services.chunker_service import ChunkerService
from app.services.embedding_service import EmbeddingService
from app.services.vector_store_service import VectorStoreService
from app.services.llm_service import LLMService
from app.services.entity_extractor import EntityExtractor
from app.services.relation_extractor import RelationExtractor
from app.services.graph_service import GraphService
from app.services.retrieval_service import RetrievalService
from app.services.reranker_service import RerankerService
from app.services.planner_service import GoalPlannerService
from app.services.qa_service import QAService
from app.services.document_service import DocumentService
from app.services.rag_evaluation_service import RAGEvaluationService
from app.services.task_queue import IngestTaskQueue
from app.services.transcript_service import TranscriptService


@lru_cache()
def get_document_store() -> DocumentStore:
    return DocumentStore(settings.db_path)


@lru_cache()
def get_evaluation_store() -> EvaluationStore:
    return EvaluationStore(settings.db_path)


@lru_cache()
def get_qa_history_store() -> QAHistoryStore:
    return QAHistoryStore(settings.db_path)


@lru_cache()
def get_transcript_store() -> TranscriptStore:
    return TranscriptStore(settings.db_path)


@lru_cache()
def get_task_queue() -> IngestTaskQueue:
    return IngestTaskQueue(
        store=get_document_store(),
        worker_count=settings.ingest_worker_count,
        maxsize=settings.ingest_queue_maxsize,
    )


@lru_cache()
def get_llm_client() -> OpenAILLMClient:
    return OpenAILLMClient(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        embedding_model=settings.llm_embedding_model,
    )


@lru_cache()
def get_vector_store() -> ChromaVectorStore:
    return ChromaVectorStore(
        host=settings.chroma_host,
        port=settings.chroma_port,
        persist_dir=settings.chroma_persist_dir,
    )


@lru_cache()
def get_graph_store() -> Neo4jGraphStore:
    return Neo4jGraphStore(
        uri=settings.neo4j_uri,
        user=settings.neo4j_user,
        password=settings.neo4j_password,
    )


@lru_cache()
def get_llm_service() -> LLMService:
    return LLMService(get_llm_client())


@lru_cache()
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService(get_llm_client())


@lru_cache()
def get_parser_service() -> ParserService:
    return ParserService()


@lru_cache()
def get_chunker_service() -> ChunkerService:
    return ChunkerService()


@lru_cache()
def get_vector_store_service() -> VectorStoreService:
    return VectorStoreService(get_vector_store())


@lru_cache()
def get_graph_service() -> GraphService:
    return GraphService(get_graph_store())


@lru_cache()
def get_reranker_service() -> RerankerService:
    return RerankerService(settings.rag_rerank_model)


@lru_cache()
def get_goal_planner_service() -> GoalPlannerService:
    return GoalPlannerService()


@lru_cache()
def get_entity_extractor() -> EntityExtractor:
    return EntityExtractor(get_llm_service())


@lru_cache()
def get_relation_extractor() -> RelationExtractor:
    return RelationExtractor(get_llm_service())


@lru_cache()
def get_retrieval_service() -> RetrievalService:
    return RetrievalService(
        embedding=get_embedding_service(),
        vector_store=get_vector_store_service(),
        graph=get_graph_service(),
        llm=get_llm_service(),
        reranker=get_reranker_service(),
    )


@lru_cache()
def get_qa_service() -> QAService:
    return QAService(
        retrieval=get_retrieval_service(),
        llm=get_llm_service(),
        planner=get_goal_planner_service(),
    )


@lru_cache()
def get_document_service() -> DocumentService:
    return DocumentService(
        store=get_document_store(),
        parser=get_parser_service(),
        chunker=get_chunker_service(),
        embedding=get_embedding_service(),
        vector_store=get_vector_store_service(),
        entity_extractor=get_entity_extractor(),
        relation_extractor=get_relation_extractor(),
        graph_service=get_graph_service(),
        task_queue=get_task_queue(),
    )


@lru_cache()
def get_rag_evaluation_service() -> RAGEvaluationService:
    return RAGEvaluationService(
        retrieval=get_retrieval_service(),
        qa=get_qa_service(),
        store=get_evaluation_store(),
    )


@lru_cache()
def get_transcript_service() -> TranscriptService:
    return TranscriptService(get_transcript_store())
