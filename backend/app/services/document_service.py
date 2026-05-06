"""Document management service — upload, async ingest pipeline, status tracking."""

import asyncio
import json
import logging
import os
import uuid
from fastapi import UploadFile

from app.config import settings
from app.models.document import IngestResult
from app.core.document_store import DocumentStore, _now
from app.services.parser_service import ParseResult, ParserService
from app.services.chunker_service import ChunkerService
from app.services.embedding_service import EmbeddingService
from app.services.vector_store_service import VectorStoreService
from app.services.entity_extractor import EntityExtractor
from app.services.relation_extractor import RelationExtractor
from app.services.graph_service import GraphService
from app.services.task_queue import IngestTaskQueue
from app.utils.file_utils import (
    generate_doc_id, save_upload_file, compute_file_hash, validate_upload_file,
)

logger = logging.getLogger(__name__)

UPLOAD_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "uploads"
)
PARSED_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "parsed"
)

INGEST_PROFILE_STANDARD = "standard"
INGEST_PROFILE_BOOK = "book"
INGEST_PROFILES = {INGEST_PROFILE_STANDARD, INGEST_PROFILE_BOOK}


class DocumentService:
    """Document lifecycle: upload → process → status → reprocess → delete."""

    def __init__(
        self,
        store: DocumentStore,
        parser: ParserService,
        chunker: ChunkerService,
        embedding: EmbeddingService,
        vector_store: VectorStoreService,
        entity_extractor: EntityExtractor,
        relation_extractor: RelationExtractor,
        graph_service: GraphService,
        task_queue: IngestTaskQueue | None = None,
    ):
        self._store = store
        self._parser = parser
        self._chunker = chunker
        self._embedding = embedding
        self._vector_store = vector_store
        self._entity_extractor = entity_extractor
        self._relation_extractor = relation_extractor
        self._graph = graph_service
        self._task_queue = task_queue

    # ── Upload (decoupled from processing) ──────────────────────

    async def upload(self, file: UploadFile, force: bool = False) -> dict:
        filename = file.filename or "unknown"
        content = await file.read()
        file_type = validate_upload_file(
            filename=filename,
            content_type=file.content_type,
            content=content,
            max_size_bytes=settings.max_upload_size_bytes,
        )
        file_hash = compute_file_hash(content)
        doc_id = generate_doc_id()

        # Dedup check
        if not force:
            existing = await self._store.get_document_by_hash(file_hash)
            if existing is not None:
                logger.info(f"重复文档, 返回已有记录: {existing['doc_id']}")
                return {
                    **existing,
                    "metadata": existing.get("metadata", {}),
                }

        # Save file
        file_path = await save_upload_file(UPLOAD_DIR, content, filename)

        # Create document record
        doc = {
            "doc_id": doc_id,
            "filename": os.path.basename(file_path),
            "original_filename": filename,
            "file_type": file_type,
            "file_size": len(content),
            "file_hash": file_hash,
            "storage_path": file_path,
            "status": "uploaded",
            "progress": 0.0,
            "current_step": "",
            "uploaded_at": _now(),
            "chunker_version": "2.0",
            "embedding_model": settings.llm_embedding_model,
        }
        await self._store.insert_document(doc)

        logger.info(f"文档已上传: doc_id={doc_id}, hash={file_hash[:12]}...")
        return await self._store.get_document(doc_id) or doc

    # ── Process (async background) ──────────────────────────────

    async def process(
        self,
        doc_id: str,
        ingest_profile: str = INGEST_PROFILE_STANDARD,
        build_graph: bool | None = None,
    ) -> dict:
        """Trigger ingest pipeline for a document."""
        doc = await self._store.get_document(doc_id)
        if doc is None:
            raise ValueError(f"文档不存在: {doc_id}")
        if doc["status"] == "deleted":
            raise ValueError(f"文档已删除，无法处理: {doc_id}")
        active_task = await self._store.get_active_task(doc_id)
        if active_task is not None:
            return {
                "doc_id": doc_id,
                "task_id": active_task["task_id"],
                "message": "已有处理任务正在执行",
            }
        if doc["status"] == "completed":
            raise ValueError("文档已完成，如需重新处理请使用 reprocess")
        if doc["status"] == "failed":
            raise ValueError("文档处理失败，如需重试请使用 reprocess")
        if self._task_queue is None:
            raise RuntimeError("入库任务队列尚未启动")

        profile = self._normalize_ingest_profile(ingest_profile)
        await self._set_ingest_profile(doc, profile, build_graph=build_graph)

        task_id = uuid.uuid4().hex[:12]
        task = {
            "task_id": task_id,
            "doc_id": doc_id,
            "task_type": "ingest",
            "status": "pending",
            "progress": 0.0,
            "current_step": "",
        }
        await self._store.create_task(task)

        await self._task_queue.enqueue(doc_id, task_id)

        return {
            "doc_id": doc_id,
            "task_id": task_id,
            "ingest_profile": profile,
            "build_graph": self._resolve_build_graph(profile, build_graph, doc),
            "message": "处理任务已创建，已加入后台队列",
        }

    async def reprocess(
        self,
        doc_id: str,
        ingest_profile: str | None = None,
        build_graph: bool | None = None,
    ) -> dict:
        """Clean old indexes and re-run ingest."""
        doc = await self._store.get_document(doc_id)
        if doc is None:
            raise ValueError(f"文档不存在: {doc_id}")
        if doc["status"] == "deleted":
            raise ValueError(f"文档已删除，无法重新处理: {doc_id}")
        active_task = await self._store.get_active_task(doc_id)
        if active_task is not None:
            return {
                "doc_id": doc_id,
                "task_id": active_task["task_id"],
                "message": "已有处理任务正在执行",
            }

        # Clean old indexes
        try:
            await self._vector_store.delete_by_doc_id(doc_id)
        except Exception as e:
            logger.warning(f"向量清理失败 (non-fatal): {e}")
        try:
            await self._graph.delete_by_doc_id(doc_id)
        except Exception as e:
            logger.warning(f"图谱清理失败 (non-fatal): {e}")

        # Reset status
        await self._store.update_status(
            doc_id, "uploaded", progress=0.0, current_step="",
            error_message=None, warning=None,
            chunk_count=0, entity_count=0, relation_count=0,
        )

        profile = ingest_profile or self._get_ingest_profile(doc)
        graph_enabled = build_graph
        if graph_enabled is None and profile == INGEST_PROFILE_BOOK:
            graph_enabled = self._get_book_build_graph(doc)
        return await self.process(doc_id, ingest_profile=profile, build_graph=graph_enabled)

    # ── Parse preview / correction ─────────────────────────────

    async def get_parse_preview(self, doc_id: str, force: bool = False) -> dict:
        doc = await self._store.get_document(doc_id)
        if doc is None:
            raise ValueError(f"文档不存在: {doc_id}")
        if doc["status"] == "deleted":
            raise ValueError(f"文档已删除: {doc_id}")

        artifact = None if force else self._load_parse_artifact(doc_id)
        if artifact is None:
            parse_result = await self._parser.parse(doc["storage_path"], doc["file_type"])
            artifact = self._save_parse_artifact(
                doc_id,
                text=parse_result.text,
                source="parser",
                metadata=parse_result.metadata,
                warnings=parse_result.warnings,
                manual=False,
            )

        text = artifact.get("text", "")
        metadata = dict(artifact.get("metadata") or {})
        paragraphs = metadata.get("paragraphs") if not artifact.get("manual") else None
        chunks = await self._chunker.chunk(
            text,
            chunk_size=settings.chunk_size_v2,
            overlap=settings.chunk_overlap_v2,
            doc_id=doc_id,
            paragraphs=paragraphs,
        )
        return {
            "doc_id": doc_id,
            "filename": doc.get("original_filename") or doc.get("filename"),
            "source": artifact.get("source", "parser"),
            "manual": bool(artifact.get("manual")),
            "text": text,
            "char_count": len(text),
            "metadata": self._public_parse_metadata(metadata),
            "warnings": artifact.get("warnings") or [],
            "updated_at": artifact.get("updated_at"),
            "chunk_count": len(chunks),
            "chunks_preview": [
                {
                    "chunk_index": chunk.chunk_index,
                    "text": chunk.text,
                    "page_num": chunk.page_num,
                    "section_title": chunk.section_title,
                    "token_count": chunk.token_count,
                }
                for chunk in chunks[:12]
            ],
        }

    async def save_parse_correction(
        self,
        doc_id: str,
        text: str,
        note: str = "",
        reprocess: bool = False,
    ) -> dict:
        doc = await self._store.get_document(doc_id)
        if doc is None:
            raise ValueError(f"文档不存在: {doc_id}")
        if doc["status"] == "deleted":
            raise ValueError(f"文档已删除: {doc_id}")
        active_task = await self._store.get_active_task(doc_id)
        if active_task is not None:
            raise ValueError("文档正在处理，不能保存解析修正")

        clean_text = text.strip()
        if not clean_text:
            raise ValueError("修正文内容不能为空")

        previous = self._load_parse_artifact(doc_id) or {}
        previous_metadata = dict(previous.get("metadata") or {})
        artifact = self._save_parse_artifact(
            doc_id,
            text=clean_text,
            source="manual",
            metadata={
                "correction_note": note.strip(),
                "previous_source": previous.get("source", "parser"),
                "previous_char_count": len(previous.get("text", "")),
                **{k: v for k, v in previous_metadata.items() if k != "paragraphs"},
            },
            warnings=[],
            manual=True,
            note=note.strip(),
        )

        doc_metadata = dict(doc.get("metadata") or {})
        doc_metadata.update({
            "parse_corrected": True,
            "parse_corrected_at": artifact["updated_at"],
            "parse_char_count": len(clean_text),
            "parse_correction_note": note.strip(),
        })
        await self._store.update_metadata(doc_id, doc_metadata)

        result = {
            "doc_id": doc_id,
            "manual": True,
            "char_count": len(clean_text),
            "updated_at": artifact["updated_at"],
            "reprocess": None,
        }
        if reprocess:
            result["reprocess"] = await self.reprocess(doc_id)
        return result

    # ── Status query ────────────────────────────────────────────

    async def get_status(self, doc_id: str) -> dict | None:
        doc = await self._store.get_document(doc_id)
        if doc is None:
            return None
        task = await self._store.get_latest_task(doc_id)
        return {
            "doc_id": doc["doc_id"],
            "filename": doc["filename"],
            "original_filename": doc["original_filename"],
            "file_type": doc["file_type"],
            "file_size": doc["file_size"],
            "status": doc["status"],
            "progress": doc["progress"],
            "current_step": doc["current_step"],
            "error_message": doc["error_message"],
            "warning": doc["warning"],
            "chunk_count": doc["chunk_count"],
            "entity_count": doc["entity_count"],
            "relation_count": doc["relation_count"],
            "uploaded_at": doc["uploaded_at"],
            "processed_at": doc["processed_at"],
            "metadata": doc.get("metadata", {}),
            "latest_task": {
                "task_id": task["task_id"],
                "status": task["status"],
                "progress": task["progress"],
                "logs": task.get("logs", []),
            } if task else None,
        }

    # ── Ingest pipeline (runs as background task) ───────────────

    async def run_ingest_task(
        self,
        doc_id: str,
        task_id: str,
        clean_before_run: bool = False,
    ) -> None:
        await self._run_ingest_pipeline(doc_id, task_id, clean_before_run=clean_before_run)

    async def _run_ingest_pipeline(
        self,
        doc_id: str,
        task_id: str,
        clean_before_run: bool = False,
    ) -> None:
        """Background pipeline with per-step status updates."""
        doc = await self._store.get_document(doc_id)
        if doc is None:
            return

        await self._store.update_task(task_id, "running", started_at=_now())
        await self._store.append_task_log(task_id, "INFO", f"开始处理文档: {doc['original_filename']}")
        ingest_profile = self._get_ingest_profile(doc)
        skip_graph_extraction = self._should_skip_graph_extraction(doc, ingest_profile)
        await self._store.append_task_log(
            task_id,
            "INFO",
            f"入库模式: {self._ingest_profile_label(ingest_profile)}",
        )
        if ingest_profile == INGEST_PROFILE_BOOK:
            await self._store.append_task_log(
                task_id,
                "INFO",
                f"书籍图谱抽取: {'关闭' if skip_graph_extraction else '开启'}",
            )

        try:
            if clean_before_run:
                await self._store.append_task_log(task_id, "WARNING", "恢复运行中断任务，先清理旧索引后重新入库")
                try:
                    await self._vector_store.delete_by_doc_id(doc_id)
                except Exception as e:
                    logger.warning(f"恢复任务时向量清理失败 (non-fatal): {e}")
                try:
                    await self._graph.delete_by_doc_id(doc_id)
                except Exception as e:
                    logger.warning(f"恢复任务时图谱清理失败 (non-fatal): {e}")

            # Step 1: Parse
            await self._step(doc_id, task_id, "parsing", 0.05)

            parse_result = await self._get_ingest_parse_result(doc, task_id)
            text = parse_result.text
            # Merge parser metadata into document metadata
            doc_meta = dict(doc.get("metadata", {}))
            doc_meta.update(parse_result.metadata)
            doc_meta["ingest_profile"] = ingest_profile
            if ingest_profile == INGEST_PROFILE_BOOK:
                doc_meta["document_kind"] = "book"
                doc_meta["book_build_graph"] = not skip_graph_extraction
                doc_meta["graph_extraction_skipped"] = skip_graph_extraction
            await self._store.update_metadata(doc_id, doc_meta)
            warning = "; ".join(parse_result.warnings) if parse_result.warnings else None
            await self._store.update_status(
                doc_id, "parsed", progress=0.15, current_step="parsed",
                warning=warning,
            )
            await self._store.append_task_log(task_id, "INFO", f"解析完成, 文本长度: {len(text)} 字符")
            if parse_result.warnings:
                for w in parse_result.warnings:
                    await self._store.append_task_log(task_id, "WARNING", w)

            # Step 2: Chunk
            await self._step(doc_id, task_id, "chunking", 0.20)

            paragraphs_meta = parse_result.metadata.get("paragraphs")
            chunk_size, chunk_overlap = self._chunking_config(ingest_profile)
            chunks = await self._chunker.chunk(
                text,
                chunk_size=chunk_size,
                overlap=chunk_overlap,
                doc_id=doc_id,
                paragraphs=paragraphs_meta,
            )
            await self._store.update_status(
                doc_id, "chunking", progress=0.30,
                chunk_count=len(chunks),
            )
            await self._store.append_task_log(task_id, "INFO", f"切分完成: {len(chunks)} 个 Chunk")

            # Step 3: Embedding
            await self._step(doc_id, task_id, "embedding", 0.35)

            chunk_texts = [c.text for c in chunks]
            embeddings = await self._embedding.embed_texts(chunk_texts)
            await self._vector_store.index_chunks(chunks, embeddings, doc_id)
            await self._store.update_status(doc_id, "embedding", progress=0.50)
            await self._store.append_task_log(task_id, "INFO", f"向量化完成: {len(embeddings)} 个向量")

            if skip_graph_extraction:
                await self._step(doc_id, task_id, "indexing_graph", 0.95)
                await self._store.append_task_log(
                    task_id,
                    "INFO",
                    "书籍模式已完成向量入库，跳过逐 Chunk 实体/关系抽取",
                )
                await self._store.update_status(
                    doc_id, "completed", progress=1.0,
                    current_step="completed",
                    chunk_count=len(chunks),
                    entity_count=0,
                    relation_count=0,
                )
                await self._store.update_task(task_id, "completed", progress=1.0)
                await self._store.append_task_log(
                    task_id,
                    "INFO",
                    f"入库完成: profile={ingest_profile}, chunks={len(chunks)}, entities=0, relations=0",
                )
                logger.info(f"文档 {doc_id} 书籍模式入库完成")
                return

            # Step 4: Entity extraction
            await self._step(doc_id, task_id, "extracting_entities", 0.55)

            entities = await self._entity_extractor.extract(text, chunks=chunks)
            await self._graph.upsert_entities(entities, doc_id)
            await self._store.update_status(
                doc_id, "extracting_entities", progress=0.70,
                entity_count=len(entities),
            )
            await self._store.append_task_log(task_id, "INFO", f"实体抽取完成: {len(entities)} 个实体")

            # Step 5: Relation extraction
            await self._step(doc_id, task_id, "extracting_relations", 0.75)

            relations = await self._relation_extractor.extract(text, entities, chunks=chunks)
            await self._graph.upsert_relations(relations, doc_id)
            await self._store.update_status(
                doc_id, "extracting_relations", progress=0.85,
                relation_count=len(relations),
            )
            await self._store.append_task_log(task_id, "INFO", f"关系抽取完成: {len(relations)} 条关系")

            # Step 6: Done
            await self._step(doc_id, task_id, "indexing_graph", 0.95)

            await self._store.update_status(
                doc_id, "completed", progress=1.0,
                chunk_count=len(chunks),
                entity_count=len(entities),
                relation_count=len(relations),
            )
            await self._store.update_task(task_id, "completed", progress=1.0)
            await self._store.append_task_log(task_id, "INFO", f"入库完成: chunks={len(chunks)}, entities={len(entities)}, relations={len(relations)}")

            logger.info(f"文档 {doc_id} 处理完成")

        except asyncio.CancelledError:
            logger.warning(f"文档 {doc_id} 处理被取消")
            try:
                await self._store.append_task_log(task_id, "WARNING", "任务被中断，服务重启后会自动恢复")
            except Exception:
                logger.exception("记录取消日志失败: task_id=%s", task_id)
            raise
        except Exception as e:
            logger.exception(f"文档 {doc_id} 处理失败")
            await self._store.update_status(
                doc_id, "failed", progress=0.0,
                error_message=str(e),
            )
            await self._store.update_task(
                task_id, "failed", progress=0.0,
                error_message=str(e),
            )
            await self._store.append_task_log(task_id, "ERROR", f"处理失败: {e}")

    async def _step(self, doc_id: str, task_id: str, status: str, progress: float) -> None:
        await self._store.update_status(doc_id, status, progress=progress, current_step=status)

    def _normalize_ingest_profile(self, ingest_profile: str | None) -> str:
        profile = (ingest_profile or INGEST_PROFILE_STANDARD).strip().lower()
        if profile not in INGEST_PROFILES:
            raise ValueError(f"不支持的入库模式: {ingest_profile}")
        return profile

    def _get_ingest_profile(self, doc: dict) -> str:
        metadata = doc.get("metadata") or {}
        return self._normalize_ingest_profile(metadata.get("ingest_profile"))

    def _resolve_build_graph(
        self,
        ingest_profile: str,
        build_graph: bool | None,
        doc: dict | None = None,
    ) -> bool:
        if ingest_profile != INGEST_PROFILE_BOOK:
            return True
        if build_graph is not None:
            return bool(build_graph)
        if doc is not None:
            return self._get_book_build_graph(doc)
        return not bool(settings.book_skip_graph_extraction)

    def _get_book_build_graph(self, doc: dict) -> bool:
        metadata = doc.get("metadata") or {}
        if "book_build_graph" in metadata:
            return bool(metadata.get("book_build_graph"))
        if "graph_extraction_skipped" in metadata:
            return not bool(metadata.get("graph_extraction_skipped"))
        return not bool(settings.book_skip_graph_extraction)

    def _should_skip_graph_extraction(self, doc: dict, ingest_profile: str) -> bool:
        if ingest_profile != INGEST_PROFILE_BOOK:
            return False
        return not self._get_book_build_graph(doc)

    async def _set_ingest_profile(
        self,
        doc: dict,
        ingest_profile: str,
        build_graph: bool | None = None,
    ) -> None:
        metadata = dict(doc.get("metadata") or {})
        resolved_build_graph = self._resolve_build_graph(ingest_profile, build_graph, doc)
        metadata["ingest_profile"] = ingest_profile
        metadata["document_kind"] = "book" if ingest_profile == INGEST_PROFILE_BOOK else "document"
        metadata["book_build_graph"] = resolved_build_graph if ingest_profile == INGEST_PROFILE_BOOK else True
        metadata["graph_extraction_skipped"] = ingest_profile == INGEST_PROFILE_BOOK and not resolved_build_graph
        await self._store.update_metadata(doc["doc_id"], metadata)

    def _ingest_profile_label(self, ingest_profile: str) -> str:
        if ingest_profile == INGEST_PROFILE_BOOK:
            return "专业书籍（向量优先，跳过逐 Chunk 图谱抽取）"
        return "标准入库（向量 + 图谱）"

    def _chunking_config(self, ingest_profile: str) -> tuple[int, int]:
        if ingest_profile == INGEST_PROFILE_BOOK:
            return settings.book_chunk_size, settings.book_chunk_overlap
        return settings.chunk_size_v2, settings.chunk_overlap_v2

    def _parse_artifact_path(self, doc_id: str) -> str:
        safe_doc_id = "".join(ch for ch in doc_id if ch.isalnum() or ch in ("-", "_"))
        return os.path.join(PARSED_DIR, f"{safe_doc_id}.json")

    def _load_parse_artifact(self, doc_id: str) -> dict | None:
        path = self._parse_artifact_path(doc_id)
        if not os.path.exists(path):
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return None
            data.setdefault("metadata", {})
            data.setdefault("warnings", [])
            data.setdefault("text", "")
            return data
        except Exception as e:
            logger.warning("读取解析缓存失败 doc_id=%s: %s", doc_id, e)
            return None

    def _save_parse_artifact(
        self,
        doc_id: str,
        text: str,
        source: str,
        metadata: dict | None = None,
        warnings: list[str] | None = None,
        manual: bool = False,
        note: str = "",
    ) -> dict:
        os.makedirs(PARSED_DIR, exist_ok=True)
        artifact = {
            "doc_id": doc_id,
            "source": source,
            "manual": manual,
            "text": text,
            "metadata": metadata or {},
            "warnings": warnings or [],
            "note": note,
            "updated_at": _now(),
        }
        with open(self._parse_artifact_path(doc_id), "w", encoding="utf-8") as f:
            json.dump(artifact, f, ensure_ascii=False)
        return artifact

    def _public_parse_metadata(self, metadata: dict) -> dict:
        return {key: value for key, value in metadata.items() if key != "paragraphs"}

    async def _get_ingest_parse_result(self, doc: dict, task_id: str) -> ParseResult:
        artifact = self._load_parse_artifact(doc["doc_id"])
        if artifact and artifact.get("manual"):
            await self._store.append_task_log(task_id, "INFO", "使用人工修正后的解析文本入库")
            return ParseResult(
                text=artifact.get("text", ""),
                metadata=dict(artifact.get("metadata") or {}),
                warnings=list(artifact.get("warnings") or []),
            )

        parse_result = await self._parser.parse(doc["storage_path"], doc["file_type"])
        self._save_parse_artifact(
            doc["doc_id"],
            text=parse_result.text,
            source="parser",
            metadata=parse_result.metadata,
            warnings=parse_result.warnings,
            manual=False,
        )
        return parse_result

    # ── Delete ──────────────────────────────────────────────────

    async def delete_document(self, doc_id: str) -> dict:
        doc = await self._store.get_document(doc_id)
        if doc is None:
            raise ValueError(f"文档不存在: {doc_id}")
        if doc["status"] == "deleted":
            raise ValueError(f"文档已删除: {doc_id}")

        stats = {
            "doc_id": doc_id,
            "deleted_chunks": 0,
            "deleted_relations": 0,
            "deleted_entities": 0,
        }
        # Vector cleanup
        try:
            count_before = await self._vector_store.count()
            await self._vector_store.delete_by_doc_id(doc_id)
            count_after = await self._vector_store.count()
            stats["deleted_chunks"] = count_before - count_after
        except Exception as e:
            logger.warning(f"向量删除失败: {e}")

        # Graph safe delete
        try:
            graph_stats = await self._graph.safe_delete_by_doc_id(doc_id)
            stats["deleted_relations"] = graph_stats["deleted_relations"]
            stats["deleted_entities"] = graph_stats["deleted_entities"]
        except Exception as e:
            logger.warning(f"图谱删除失败: {e}")

        # Soft delete metadata
        await self._store.soft_delete_document(doc_id)
        logger.info(f"文档 {doc_id} 已删除: {stats}")
        return stats

    # ── List ────────────────────────────────────────────────────

    async def list_documents(self, page: int = 1, size: int = 20) -> dict:
        items, total = await self._store.list_documents(page=page, size=size)
        return {"items": items, "total": total, "page": page, "size": size}
