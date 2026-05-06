"""Lightweight structured tracing for RAG flows."""

from __future__ import annotations

from contextlib import contextmanager
from time import perf_counter
import logging
import uuid

logger = logging.getLogger(__name__)


class RAGTrace:
    def __init__(self, name: str, enabled: bool = True, attributes: dict | None = None):
        self.trace_id = uuid.uuid4().hex[:16]
        self.name = name
        self.enabled = enabled
        self.attributes = attributes or {}
        self.spans: list[dict] = []
        self._started = perf_counter()

    def set_attribute(self, key: str, value) -> None:
        if self.enabled:
            self.attributes[key] = value

    @contextmanager
    def span(self, name: str, **attributes):
        if not self.enabled:
            yield
            return
        started = perf_counter()
        error = None
        try:
            yield
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            elapsed_ms = round((perf_counter() - started) * 1000, 2)
            span = {
                "name": name,
                "duration_ms": elapsed_ms,
                "attributes": attributes,
            }
            if error:
                span["error"] = error
            self.spans.append(span)
            logger.info(
                "rag_span trace_id=%s name=%s duration_ms=%s attrs=%s error=%s",
                self.trace_id,
                name,
                elapsed_ms,
                attributes,
                error or "",
            )

    def finish(self, **attributes) -> None:
        if not self.enabled:
            return
        self.attributes.update(attributes)
        elapsed_ms = round((perf_counter() - self._started) * 1000, 2)
        logger.info(
            "rag_trace trace_id=%s name=%s duration_ms=%s attrs=%s spans=%s",
            self.trace_id,
            self.name,
            elapsed_ms,
            self.attributes,
            self.spans,
        )
