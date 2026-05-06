from collections import OrderedDict
import logging
import re

from app.config import settings
from app.core.prompts import FIRE_ORIGIN_SYSTEM_PROMPT
from app.core.rag_trace import RAGTrace
from app.models.agent import GoalPlan
from app.models.qa import AnswerResult, Source
from app.services.llm_service import LLMService
from app.services.planner_service import GoalPlannerService
from app.services.retrieval_service import RetrievalResult, RetrievalService

logger = logging.getLogger(__name__)


class QAService:
    """问答编排: 规划 → 检索 → 构建 Prompt → LLM 生成 → 后处理"""

    def __init__(
        self,
        retrieval: RetrievalService,
        llm: LLMService,
        planner: GoalPlannerService | None = None,
    ):
        self._retrieval = retrieval
        self._llm = llm
        self._planner = planner

    async def answer(
        self,
        question: str,
        case_facts: str = "",
        use_graph: bool = True,
        top_k: int = 5,
        use_rewrite: bool = True,
        use_rerank: bool = True,
    ) -> AnswerResult:
        trace = RAGTrace(
            "qa",
            enabled=settings.rag_trace_enabled,
            attributes={
                "question": question,
                "case_facts_length": len(case_facts.strip()),
            },
        )

        plan: GoalPlan | None = None
        if self._planner is not None:
            with trace.span("planning"):
                plan = self._planner.plan(question, case_facts=case_facts)
            trace.set_attribute("task_type", plan.route)
            trace.set_attribute("plan_objective", plan.objective)
            trace.set_attribute("planner_queries", plan.search_queries)

        effective_use_graph = use_graph or (plan.route == "fire_origin" if plan else False)
        effective_use_rewrite = use_rewrite
        if plan and plan.search_queries and plan.route != "general_qa":
            effective_use_rewrite = False

        with trace.span("retrieval", use_graph=effective_use_graph, top_k=top_k, plan_route=plan.route if plan else ""):
            if plan and plan.search_queries and plan.route != "general_qa":
                results = await self._planned_retrieval(
                    queries=plan.search_queries,
                    top_k=top_k,
                    use_graph=effective_use_graph,
                    use_rewrite=effective_use_rewrite,
                    use_rerank=use_rerank,
                    trace=trace,
                )
                rewritten_queries = plan.search_queries
            else:
                results = await self._retrieval.hybrid_search(
                    question,
                    top_k_vector=top_k,
                    top_k_graph=top_k if effective_use_graph else 0,
                    use_rewrite=effective_use_rewrite,
                    use_rerank=use_rerank,
                    trace=trace,
                )
                rewritten_queries = trace.attributes.get("query_variants", [question])

        context_parts: list[str] = []
        if case_facts.strip():
            context_parts.append(f"用户补充事实：\n{case_facts.strip()}")

        sources: list[Source] = []
        entities = OrderedDict()
        citation_refs: list[str] = []

        for i, r in enumerate(results, start=1):
            meta = r.metadata
            doc_id = meta.get("doc_id", "")
            page_num = meta.get("page_num")
            filename = meta.get("filename") or meta.get("name") or doc_id or f"来源{i}"
            chunk_index = meta.get("chunk_index", 0)
            source_type = getattr(r, "source", "vector")
            source_label = f"[{i}] 文件：{filename} | chunk={chunk_index}"
            if page_num is not None:
                source_label += f" | 页码={page_num}"
            source_label += f" | 来源类型={source_type} | 分数={r.score:.4f}"
            context_parts.append(f"{source_label}\n内容：{r.text}")
            sources.append(Source(
                citation_id=i,
                doc_id=doc_id,
                filename=filename,
                chunk_text=r.text[:800],
                chunk_index=chunk_index,
                page_num=page_num,
                score=r.score,
                source_type=source_type,
                query_variant=meta.get("query_variant", ""),
            ))
            citation_refs.append(self._format_reference_line(i, filename, chunk_index, page_num))

            entity_name = meta.get("name")
            if entity_name and entity_name not in entities:
                entities[entity_name] = None

        context = "\n\n---\n\n".join(context_parts) if context_parts else "暂无相关资料"
        if citation_refs:
            context += "\n\n参考文献索引：\n" + "\n".join(citation_refs)

        if not citation_refs:
            answer_text = self._no_evidence_answer(plan)
            trace.finish(source_count=0, model="", task_type=plan.route if plan else "general_qa")
            return AnswerResult(
                answer=answer_text,
                sources=[],
                entities=[],
                model="",
                trace_id=trace.trace_id,
                rewritten_queries=rewritten_queries,
                plan=plan,
            )

        system_prompt = self._build_system_prompt(plan, context, list(entities.keys())[:20])

        with trace.span("llm_generate", source_count=len(sources), entity_count=len(entities)):
            answer_text, model = await self._llm.generate_answer(
                question=question,
                context=context,
                entities=list(entities.keys())[:20],
                system_prompt=system_prompt,
            )
        answer_text = self._finalize_answer(answer_text, citation_refs)
        trace.finish(source_count=len(sources), model=model, task_type=plan.route if plan else "general_qa")

        return AnswerResult(
            answer=answer_text,
            sources=sources,
            entities=list(entities.keys()),
            model=model,
            trace_id=trace.trace_id,
            rewritten_queries=rewritten_queries,
            plan=plan,
        )

    async def _planned_retrieval(
        self,
        queries: list[str],
        top_k: int,
        use_graph: bool,
        use_rewrite: bool,
        use_rerank: bool,
        trace: RAGTrace,
    ) -> list[RetrievalResult]:
        merged: dict[str, RetrievalResult] = {}
        for query in queries[:3]:
            with trace.span("planned_query", query=query, top_k=top_k):
                partial = await self._retrieval.hybrid_search(
                    query,
                    top_k_vector=top_k,
                    top_k_graph=top_k if use_graph else 0,
                    use_rewrite=use_rewrite,
                    use_rerank=use_rerank,
                    trace=trace,
                )
            for item in partial:
                existing = merged.get(item.id)
                if existing is None or item.score > existing.score:
                    merged[item.id] = item
        return sorted(merged.values(), key=lambda item: item.score, reverse=True)

    def _build_system_prompt(self, plan: GoalPlan | None, context: str, entities: list[str]) -> str | None:
        if plan is None:
            return None
        if plan.route == "fire_origin":
            return FIRE_ORIGIN_SYSTEM_PROMPT.format(
                plan_summary=self._format_plan_summary(plan),
                context=context,
                entities=", ".join(entities) if entities else "无",
            )
        return None

    def _format_plan_summary(self, plan: GoalPlan) -> str:
        lines = [
            f"- 任务类型：{plan.task_type}",
            f"- 目标：{plan.objective}",
            f"- 概要：{plan.summary}",
        ]
        if plan.priority_sources:
            lines.append(f"- 优先来源：{'；'.join(plan.priority_sources)}")
        if plan.search_queries:
            lines.append("- 检索查询：")
            lines.extend(f"  - {query}" for query in plan.search_queries)
        if plan.steps:
            lines.append("- 流程步骤：")
            for step in plan.steps:
                lines.append(f"  - {step.title}：{step.purpose}")
        if plan.evidence_checks:
            lines.append("- 证据清单：")
            for check in plan.evidence_checks:
                lines.append(f"  - {check.category}：{'；'.join(check.items)}")
        if plan.stop_conditions:
            lines.append("- 停止条件：")
            lines.extend(f"  - {item}" for item in plan.stop_conditions)
        return "\n".join(lines)

    def _finalize_answer(self, answer_text: str, citation_refs: list[str]) -> str:
        answer_text = answer_text.strip()
        if not citation_refs:
            return answer_text

        answer_text = self._normalize_sections(answer_text)
        answer_text = re.sub(r"\n?### 参考来源[\s\S]*$", "", answer_text).strip()
        answer_text = self._remove_invalid_citations(answer_text, len(citation_refs))
        answer_text = self._ensure_sentence_citations(answer_text, len(citation_refs))

        used_indexes = []
        for match in re.findall(r"\[(\d+)\]", answer_text):
            index = int(match)
            if 1 <= index <= len(citation_refs) and index not in used_indexes:
                used_indexes.append(index)

        reference_lines = [citation_refs[i - 1] for i in used_indexes] or citation_refs
        reference_block = "### 参考来源\n" + "\n".join(f"- {line}" for line in reference_lines)

        return f"{answer_text}\n\n{reference_block}".strip()

    def _normalize_sections(self, answer_text: str) -> str:
        if "### 结论" in answer_text:
            return answer_text
        return f"### 结论\n- {answer_text}".strip()

    def _remove_invalid_citations(self, answer_text: str, source_count: int) -> str:
        def replace(match: re.Match) -> str:
            value = int(match.group(1))
            return match.group(0) if 1 <= value <= source_count else ""

        return re.sub(r"\[(\d+)\]", replace, answer_text)

    def _ensure_sentence_citations(self, answer_text: str, source_count: int) -> str:
        fallback = "[1]" if source_count > 0 else ""
        lines = []
        for line in answer_text.splitlines():
            stripped = line.strip()
            if not fallback or not self._needs_citation(stripped):
                lines.append(line)
                continue
            if re.search(r"\[\d+\]\s*$", stripped):
                lines.append(line)
                continue
            trailing = ""
            if stripped[-1:] in "。！？；;":
                trailing = stripped[-1]
                stripped = stripped[:-1].rstrip()
            lines.append(f"{stripped}{fallback}{trailing}")
        return "\n".join(lines).strip()

    def _needs_citation(self, line: str) -> bool:
        if not line or line.startswith("###") or line.startswith("- ["):
            return False
        if "参考来源" in line:
            return False
        if line in {"证据不足，无法形成可靠推理", "未发现明显缺口"}:
            return False
        return line.startswith("- ") or bool(re.search(r"[。！？]$", line))

    def _no_evidence_answer(self, plan: GoalPlan | None = None) -> str:
        if plan and plan.route == "fire_origin":
            return (
                "### 目标规划\n"
                "- 当前目标是判断起火区域或起火点，但现有资料不足以完成假设检验。\n\n"
                "### 证据收集\n"
                "- 仍缺少现场勘验照片、火后状态记录、起火前状态资料、系统数据和证人早期烟火位置描述。\n\n"
                "### 痕迹分析\n"
                "- 现有资料不足以区分通风痕迹、重烧损和真实起火痕迹。\n\n"
                "### 假设检验\n"
                "- 证据不足，无法判断有效点火源、损伤一致性、时间线一致性和替代假设。\n\n"
                "### 结论\n"
                "- 证据不足，无法进一步缩小起火区域。\n\n"
                "### 证据不足\n"
                "- 缺少足以支撑起火点判断的原始证据。\n\n"
                "### 参考来源\n"
                "- 无"
            )
        if plan and plan.route == "transcript_compare":
            return (
                "### 结论\n"
                "- 依据现有资料无法完成笔录对比。\n\n"
                "### 事实依据\n"
                "- 当前没有足够的笔录原文或可比对的陈述片段。\n\n"
                "### 推理判断\n"
                "- 至少需要两份同案笔录，并且要能抽取出时间、地点、对象或行为陈述。\n\n"
                "### 证据不足\n"
                "- 缺少可对齐的陈述节点，无法稳定识别冲突。\n\n"
                "### 参考来源\n"
                "- 无"
            )
        return (
            "### 结论\n"
            "- 依据现有资料无法回答该问题。\n\n"
            "### 事实依据\n"
            "- 当前知识库没有召回可支撑该问题的证据。\n\n"
            "### 推理判断\n"
            "- 证据不足，无法形成可靠推理。\n\n"
            "### 证据不足\n"
            "- 缺少可引用的原文片段、页码或文档来源。\n\n"
            "### 参考来源\n"
            "- 无"
        )

    def _format_reference_line(self, index: int, filename: str, chunk_index: int, page_num: int | None) -> str:
        line = f"[{index}] {filename} / chunk {chunk_index}"
        if page_num is not None:
            line += f" / page {page_num}"
        return line
