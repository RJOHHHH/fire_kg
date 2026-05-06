import re
import asyncio
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

LABEL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _validate_label(label: str, kind: str = "label") -> str:
    if not LABEL_RE.match(label):
        raise ValueError(f"非法的 Neo4j {kind}: {label}")
    return label


@dataclass
class GraphNode:
    id: str
    label: str
    properties: dict = field(default_factory=dict)


@dataclass
class GraphEdge:
    from_id: str
    to_id: str
    type: str
    properties: dict = field(default_factory=dict)


@dataclass
class SubGraph:
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)


class IGraphStore(ABC):
    """图存储抽象接口"""

    @abstractmethod
    async def create_node(self, label: str, properties: dict) -> str:
        """创建节点，返回节点 ID"""

    @abstractmethod
    async def create_relationship(
        self, from_id: str, to_id: str, rel_type: str, properties: dict | None = None
    ) -> None:
        """创建关系 (按 uuid 匹配)"""

    @abstractmethod
    async def create_relationship_by_name(
        self, from_name: str, to_name: str, rel_type: str, properties: dict | None = None
    ) -> None:
        """创建关系 (按 name 属性匹配)"""

    @abstractmethod
    async def search_subgraph(self, entity_name: str, hops: int = 2) -> SubGraph:
        """按实体名检索子图"""

    @abstractmethod
    async def search_entities(
        self, keywords: list[str], labels: list[str] | None = None
    ) -> list[dict]:
        """按关键词搜索实体"""

    @abstractmethod
    async def delete_entity(self, entity_id: str) -> None:
        """删除实体及其关系"""

    @abstractmethod
    async def merge_entity(self, label: str, match_props: dict, set_props: dict, doc_id: str) -> str:
        """MERGE entity by match_props, add doc_id to source_doc_ids. Returns uuid."""

    @abstractmethod
    async def safe_delete_by_doc_id(self, doc_id: str) -> dict:
        """Safe delete: removes doc_id from sources, only deletes orphans. Returns stats."""

    @abstractmethod
    async def stats(self) -> dict:
        """图谱统计"""

    @abstractmethod
    async def list_review_items(
        self,
        item_type: str = "entity",
        status: str | None = None,
        limit: int = 100,
        quality_level: str | None = None,
    ) -> list[dict]:
        """List extracted graph entities or relationships for manual review."""

    @abstractmethod
    async def update_review_status(self, item_type: str, item_id: str, status: str, note: str = "") -> bool:
        """Update manual review status for a graph entity or relationship."""

    @abstractmethod
    async def quality_overview(self) -> dict:
        """Return graph quality and review status overview."""

    @abstractmethod
    async def update_entity(self, item_id: str, label: str, properties: dict) -> bool:
        """Update entity label and editable properties."""

    @abstractmethod
    async def update_relationship(
        self,
        item_id: str,
        from_identifier: str,
        to_identifier: str,
        rel_type: str,
        properties: dict,
    ) -> bool:
        """Update relationship endpoints, type and editable properties."""

    @abstractmethod
    async def merge_entities(self, source_id: str, target_id: str, properties: dict) -> bool:
        """Soft merge a source entity into a target entity."""


class Neo4jGraphStore(IGraphStore):
    """Neo4j 图存储实现"""

    def __init__(self, uri: str, user: str, password: str):
        self._uri = uri
        self._user = user
        self._password = password
        self._driver = None
        self._lock = asyncio.Lock()

    async def _ensure_driver(self):
        if self._driver is not None:
            return
        async with self._lock:
            if self._driver is not None:
                return
            from neo4j import AsyncGraphDatabase
            self._driver = AsyncGraphDatabase.driver(self._uri, auth=(self._user, self._password))

    async def create_node(self, label: str, properties: dict) -> str:
        _validate_label(label, "label")
        await self._ensure_driver()
        props = {k: v for k, v in properties.items() if v is not None}
        async with self._driver.session() as session:
            result = await session.run(
                f"CREATE (n:`{label}` $props) RETURN id(n) AS node_id, n.uuid AS uuid",
                props=props,
            )
            record = await result.single()
            if record is None:
                return ""
            return record.get("uuid") or str(record.get("node_id", ""))

    async def create_relationship(
        self, from_id: str, to_id: str, rel_type: str, properties: dict | None = None
    ) -> None:
        _validate_label(rel_type, "relationship type")
        await self._ensure_driver()
        props = properties or {}
        async with self._driver.session() as session:
            await session.run(
                """
                MATCH (a {uuid: $from_id})
                MATCH (b {uuid: $to_id})
                CREATE (a)-[r:`%s` $props]->(b)
                """ % rel_type,
                from_id=from_id, to_id=to_id, props=props,
            )

    async def create_relationship_by_name(
        self, from_name: str, to_name: str, rel_type: str, properties: dict | None = None
    ) -> None:
        _validate_label(rel_type, "relationship type")
        await self._ensure_driver()
        props = properties or {}
        update_props = {k: v for k, v in props.items() if k != "review_status"}
        async with self._driver.session() as session:
            await session.run(
                """
                MATCH (a {name: $from_name})
                MATCH (b {name: $to_name})
                MERGE (a)-[r:`%s`]->(b)
                ON CREATE SET r = $create_props,
                              r.source_doc_ids = [$doc_id],
                              r.source_count = 1
                WITH r
                WITH r,
                     CASE
                       WHEN r.source_doc_ids IS NULL AND r.source_doc_id IS NOT NULL THEN [r.source_doc_id]
                       WHEN r.source_doc_ids IS NULL THEN []
                       ELSE r.source_doc_ids
                     END AS current_sources
                SET r += $update_props,
                    r.review_status = coalesce(r.review_status, $review_status),
                    r.source_doc_ids = CASE
                      WHEN $doc_id IN current_sources THEN current_sources
                      ELSE current_sources + [$doc_id]
                    END,
                    r.source_count = size(CASE
                      WHEN $doc_id IN current_sources THEN current_sources
                      ELSE current_sources + [$doc_id]
                    END)
                """ % rel_type,
                from_name=from_name,
                to_name=to_name,
                create_props=props,
                update_props=update_props,
                review_status=props.get("review_status", "pending"),
                doc_id=props.get("source_doc_id", ""),
            )

    async def search_subgraph(self, entity_name: str, hops: int = 2) -> SubGraph:
        if not isinstance(hops, int) or hops < 1:
            hops = 2
        hops = min(hops, 5)
        await self._ensure_driver()
        async with self._driver.session() as session:
            result = await session.run(
                f"""
                MATCH path = (n)-[*1..{hops}]-(m)
                WHERE (n.name CONTAINS $name OR n.uuid = $name)
                  AND all(node IN nodes(path) WHERE coalesce(node.review_status, 'pending') <> 'rejected')
                  AND all(rel IN relationships(path) WHERE coalesce(rel.review_status, 'pending') <> 'rejected')
                RETURN path LIMIT 100
                """,
                name=entity_name,
            )
            nodes_map: dict[str, GraphNode] = {}
            edges: list[GraphEdge] = []
            async for record in result:
                path = record["path"]
                for node in path.nodes:
                    nid = node.get("uuid", str(node.id))
                    if nid not in nodes_map:
                        lbls = list(node.labels)
                        nodes_map[nid] = GraphNode(
                            id=nid,
                            label=lbls[0] if lbls else "Unknown",
                            properties=dict(node),
                        )
                for rel in path.relationships:
                    if rel.get("review_status", "pending") == "rejected":
                        continue
                    edges.append(GraphEdge(
                        from_id=rel.start_node.get("uuid", str(rel.start_node.id)),
                        to_id=rel.end_node.get("uuid", str(rel.end_node.id)),
                        type=rel.type,
                        properties=dict(rel),
                    ))
            return SubGraph(nodes=list(nodes_map.values()), edges=edges)

    async def search_entities(
        self, keywords: list[str], labels: list[str] | None = None
    ) -> list[dict]:
        await self._ensure_driver()
        label_filter = ""
        if labels:
            valid_labels = [lbl for lbl in labels if LABEL_RE.match(lbl)]
            if valid_labels:
                lbl_conds = " OR ".join([f"n:`{lbl}`" for lbl in valid_labels])
                label_filter = f"AND ({lbl_conds})"

        results: list[dict] = []
        async with self._driver.session() as session:
            for kw in keywords:
                result = await session.run(
                    f"""
                    MATCH (n)
                    WHERE (n.name CONTAINS $kw OR n.uuid CONTAINS $kw)
                      AND coalesce(n.review_status, 'pending') <> 'rejected' {label_filter}
                    RETURN n LIMIT 20
                    """,
                    kw=kw,
                )
                async for record in result:
                    node = record["n"]
                    lbls = list(node.labels)
                    results.append({
                        "id": node.get("uuid", str(node.id)),
                        "label": lbls[0] if lbls else "Unknown",
                        "properties": dict(node),
                    })
        return results

    async def delete_entity(self, entity_id: str) -> None:
        await self._ensure_driver()
        async with self._driver.session() as session:
            await session.run(
                "MATCH (n {uuid: $uuid}) DETACH DELETE n",
                uuid=entity_id,
            )

    async def merge_entity(
        self, label: str, match_props: dict, set_props: dict, doc_id: str
    ) -> str:
        """MERGE entity by name+type. If exists, append doc_id to source_doc_ids. Else create."""
        _validate_label(label, "label")
        await self._ensure_driver()
        async with self._driver.session() as session:
            result = await session.run(
                f"""
                MERGE (n:`{label}` {{name: $name, type: $type}})
                ON CREATE SET n = $create_props,
                              n.source_doc_ids = [$doc_id],
                              n.source_count = 1
                ON MATCH SET n += $update_props,
                             n.review_status = coalesce(n.review_status, $review_status),
                             n.source_doc_ids = CASE
                               WHEN $doc_id IN coalesce(n.source_doc_ids, []) THEN n.source_doc_ids
                               ELSE coalesce(n.source_doc_ids, []) + [$doc_id]
                             END,
                             n.source_count = size(CASE
                               WHEN $doc_id IN coalesce(n.source_doc_ids, []) THEN n.source_doc_ids
                               ELSE coalesce(n.source_doc_ids, []) + [$doc_id]
                             END)
                RETURN n.uuid AS uuid, n.source_count AS source_count
                """,
                name=match_props.get("name", ""),
                type=match_props.get("type", label),
                create_props={**match_props, **set_props},
                update_props={k: v for k, v in set_props.items() if k != "review_status"},
                review_status=set_props.get("review_status", "pending"),
                doc_id=doc_id,
            )
            record = await result.single()
            if record is None:
                return ""
            return record.get("uuid", "")

    async def safe_delete_by_doc_id(self, doc_id: str) -> dict:
        """Safe deletion: remove doc from source_doc_ids, only DETACH DELETE orphans."""
        await self._ensure_driver()
        stats = {
            "deleted_relations": 0,
            "deleted_entities": 0,
            "orphaned_entities": 0,
        }
        async with self._driver.session() as session:
            # 1. Delete legacy relationships owned only by this doc
            rel_result = await session.run(
                """
                MATCH ()-[r]->()
                WHERE r.source_doc_id = $doc_id
                  AND (r.source_doc_ids IS NULL OR size(r.source_doc_ids) <= 1)
                DELETE r
                RETURN count(r) AS cnt
                """,
                doc_id=doc_id,
            )
            rel_record = await rel_result.single()
            if rel_record:
                stats["deleted_relations"] = rel_record["cnt"]

            # 1b. Remove doc_id from multi-source relationships, delete orphan relationships.
            multi_rel_result = await session.run(
                """
                MATCH ()-[r]->()
                WHERE $doc_id IN coalesce(r.source_doc_ids, [])
                WITH r, [id IN coalesce(r.source_doc_ids, []) WHERE id <> $doc_id] AS remaining
                SET r.source_doc_ids = remaining,
                    r.source_count = size(remaining)
                WITH r, remaining
                WHERE size(remaining) = 0
                DELETE r
                RETURN count(r) AS cnt
                """,
                doc_id=doc_id,
            )
            multi_rel_record = await multi_rel_result.single()
            if multi_rel_record:
                stats["deleted_relations"] += multi_rel_record["cnt"]

            # 2. Remove doc_id from entity source_doc_ids, update source_count
            await session.run(
                """
                MATCH (n)
                WHERE $doc_id IN n.source_doc_ids
                SET n.source_doc_ids = [id IN n.source_doc_ids WHERE id <> $doc_id],
                    n.source_count = size([id IN n.source_doc_ids WHERE id <> $doc_id])
                """,
                doc_id=doc_id,
            )

            # 3. Delete entities that now have no remaining source documents
            orphan_result = await session.run(
                """
                MATCH (n)
                WHERE n.source_count = 0 AND n.source_doc_ids = []
                DETACH DELETE n
                RETURN count(n) AS cnt
                """,
            )
            orphan_record = await orphan_result.single()
            if orphan_record:
                stats["deleted_entities"] = orphan_record["cnt"]

        logger = logging.getLogger(__name__)
        logger.info(f"安全删除 doc_id={doc_id}: relations={stats['deleted_relations']}, entities={stats['deleted_entities']}")
        return stats

    # ── Original delete_by_doc_id (kept for backward compat) ────
    async def delete_by_doc_id(self, doc_id: str) -> None:
        """Legacy: DETACH DELETE all nodes with this source_doc_id (use safe_delete instead)."""
        await self._ensure_driver()
        async with self._driver.session() as session:
            await session.run(
                "MATCH (n {source_doc_id: $doc_id}) DETACH DELETE n",
                doc_id=doc_id,
            )

    async def stats(self) -> dict:
        await self._ensure_driver()
        async with self._driver.session() as session:
            node_count = await session.run("MATCH (n) RETURN count(n) AS c")
            rel_count = await session.run("MATCH ()-[r]->() RETURN count(r) AS c")
            node_labels = await session.run("MATCH (n) RETURN DISTINCT labels(n) AS lbl, count(n) AS cnt")
            quality_rows = await session.run(
                """
                MATCH (n)
                RETURN coalesce(n.quality_level, 'unrated') AS level, count(n) AS cnt
                UNION ALL
                MATCH ()-[r]->()
                RETURN coalesce(r.quality_level, 'unrated') AS level, count(r) AS cnt
                """
            )
            review_rows = await session.run(
                """
                MATCH (n)
                RETURN coalesce(n.review_status, 'pending') AS status, count(n) AS cnt
                UNION ALL
                MATCH ()-[r]->()
                RETURN coalesce(r.review_status, 'pending') AS status, count(r) AS cnt
                """
            )
            labels_list = []
            async for r in node_labels:
                lbl_arr = r["lbl"]
                labels_list.append({
                    "label": lbl_arr[0] if lbl_arr else "Unknown",
                    "count": r["cnt"],
                })
            quality_levels = await self._fold_counts(quality_rows, "level")
            review_statuses = await self._fold_counts(review_rows, "status")
            node_c = await node_count.single()
            rel_c = await rel_count.single()
            return {
                "node_count": node_c["c"] if node_c else 0,
                "relationship_count": rel_c["c"] if rel_c else 0,
                "labels": labels_list,
                "quality_levels": quality_levels,
                "review_statuses": review_statuses,
            }

    async def list_review_items(
        self,
        item_type: str = "entity",
        status: str | None = None,
        limit: int = 100,
        quality_level: str | None = None,
    ) -> list[dict]:
        await self._ensure_driver()
        safe_limit = max(1, min(int(limit or 100), 500))
        review_status = (status or "").strip()
        clean_quality = (quality_level or "").strip()
        entity_filters = []
        relation_filters = []
        if review_status:
            entity_filters.append("coalesce(n.review_status, 'pending') = $status")
            relation_filters.append("coalesce(r.review_status, 'pending') = $status")
        if clean_quality:
            entity_filters.append("coalesce(n.quality_level, 'unrated') = $quality_level")
            relation_filters.append("coalesce(r.quality_level, 'unrated') = $quality_level")
        status_filter = f"WHERE {' AND '.join(entity_filters)}" if entity_filters else ""

        async with self._driver.session() as session:
            if item_type == "relation":
                rel_status_filter = f"WHERE {' AND '.join(relation_filters)}" if relation_filters else ""
                result = await session.run(
                    f"""
                    MATCH (a)-[r]->(b)
                    {rel_status_filter}
                    RETURN elementId(r) AS id,
                           type(r) AS relation,
                           properties(r) AS properties,
                           coalesce(a.uuid, elementId(a)) AS from_id,
                           a.name AS from_name,
                           labels(a)[0] AS from_label,
                           coalesce(b.uuid, elementId(b)) AS to_id,
                           b.name AS to_name,
                           labels(b)[0] AS to_label
                    ORDER BY
                      CASE coalesce(r.review_priority, 'medium')
                        WHEN 'high' THEN 0
                        WHEN 'medium' THEN 1
                        ELSE 2
                      END,
                      coalesce(r.quality_score, 0) ASC,
                      coalesce(r.confidence, 0) ASC
                    LIMIT $limit
                    """,
                    status=review_status,
                    quality_level=clean_quality,
                    limit=safe_limit,
                )
                rows = []
                async for record in result:
                    rows.append({
                        "id": record["id"],
                        "item_type": "relation",
                        "relation": record["relation"],
                        "properties": dict(record["properties"] or {}),
                        "from": {
                            "id": record["from_id"],
                            "name": record["from_name"] or "",
                            "label": record["from_label"] or "Unknown",
                        },
                        "to": {
                            "id": record["to_id"],
                            "name": record["to_name"] or "",
                            "label": record["to_label"] or "Unknown",
                        },
                    })
                return rows

            result = await session.run(
                f"""
                MATCH (n)
                {status_filter}
                RETURN coalesce(n.uuid, elementId(n)) AS id,
                       labels(n)[0] AS label,
                       properties(n) AS properties
                ORDER BY
                  CASE coalesce(n.review_priority, 'medium')
                    WHEN 'high' THEN 0
                    WHEN 'medium' THEN 1
                    ELSE 2
                  END,
                  coalesce(n.quality_score, 0) ASC,
                  coalesce(n.confidence, 0) ASC
                LIMIT $limit
                """,
                status=review_status,
                quality_level=clean_quality,
                limit=safe_limit,
            )
            rows = []
            async for record in result:
                rows.append({
                    "id": record["id"],
                    "item_type": "entity",
                    "label": record["label"] or "Unknown",
                    "properties": dict(record["properties"] or {}),
                })
            return rows

    async def update_review_status(self, item_type: str, item_id: str, status: str, note: str = "") -> bool:
        await self._ensure_driver()
        clean_status = (status or "").strip().lower()
        if clean_status not in {"pending", "approved", "rejected"}:
            raise ValueError(f"非法审核状态: {status}")

        async with self._driver.session() as session:
            if item_type == "relation":
                result = await session.run(
                    """
                    MATCH ()-[r]->()
                    WHERE elementId(r) = $item_id
                    SET r.review_status = $status,
                        r.review_note = $note,
                        r.reviewed_at = datetime()
                    RETURN count(r) AS cnt
                    """,
                    item_id=item_id,
                    status=clean_status,
                    note=note,
                )
            else:
                result = await session.run(
                    """
                    MATCH (n)
                    WHERE n.uuid = $item_id OR elementId(n) = $item_id
                    SET n.review_status = $status,
                        n.review_note = $note,
                        n.reviewed_at = datetime()
                    RETURN count(n) AS cnt
                    """,
                    item_id=item_id,
                    status=clean_status,
                    note=note,
                )
            record = await result.single()
            return bool(record and record["cnt"] > 0)

    async def quality_overview(self) -> dict:
        await self._ensure_driver()
        async with self._driver.session() as session:
            entity_total_result = await session.run("MATCH (n) RETURN count(n) AS cnt")
            relation_total_result = await session.run("MATCH ()-[r]->() RETURN count(r) AS cnt")
            quality_result = await session.run(
                """
                MATCH (n)
                RETURN coalesce(n.quality_level, 'unrated') AS level, count(n) AS cnt
                UNION ALL
                MATCH ()-[r]->()
                RETURN coalesce(r.quality_level, 'unrated') AS level, count(r) AS cnt
                """
            )
            review_result = await session.run(
                """
                MATCH (n)
                RETURN coalesce(n.review_status, 'pending') AS status, count(n) AS cnt
                UNION ALL
                MATCH ()-[r]->()
                RETURN coalesce(r.review_status, 'pending') AS status, count(r) AS cnt
                """
            )
            issue_result = await session.run(
                """
                MATCH (n)
                UNWIND coalesce(n.quality_issues, []) AS issue
                RETURN issue, count(issue) AS cnt
                UNION ALL
                MATCH ()-[r]->()
                UNWIND coalesce(r.quality_issues, []) AS issue
                RETURN issue, count(issue) AS cnt
                """
            )
            entity_total = await entity_total_result.single()
            relation_total = await relation_total_result.single()
            quality_levels = await self._fold_counts(quality_result, "level")
            review_statuses = await self._fold_counts(review_result, "status")
            issue_counts = await self._fold_counts(issue_result, "issue")

        quality_map = {row["level"]: row["count"] for row in quality_levels}
        review_map = {row["status"]: row["count"] for row in review_statuses}
        return {
            "entity_total": entity_total["cnt"] if entity_total else 0,
            "relation_total": relation_total["cnt"] if relation_total else 0,
            "pending_total": review_map.get("pending", 0),
            "low_quality_total": quality_map.get("low", 0),
            "quality_levels": quality_levels,
            "review_statuses": review_statuses,
            "issue_counts": issue_counts,
        }

    async def _fold_counts(self, result, key_name: str) -> list[dict]:
        counts: dict[str, int] = {}
        async for row in result:
            key = row[key_name] or "unknown"
            counts[key] = counts.get(key, 0) + int(row["cnt"] or 0)
        return [
            {key_name: key, "count": count}
            for key, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        ]

    async def update_entity(self, item_id: str, label: str, properties: dict) -> bool:
        _validate_label(label, "label")
        await self._ensure_driver()
        props = {k: v for k, v in properties.items() if v is not None}
        props["type"] = label
        async with self._driver.session() as session:
            current = await session.run(
                """
                MATCH (n)
                WHERE n.uuid = $item_id OR elementId(n) = $item_id
                RETURN labels(n) AS labels
                LIMIT 1
                """,
                item_id=item_id,
            )
            record = await current.single()
            if record is None:
                return False
            labels = record["labels"] or []
            old_label = labels[0] if labels else ""
            if old_label and old_label != label and LABEL_RE.match(old_label):
                result = await session.run(
                    f"""
                    MATCH (n)
                    WHERE n.uuid = $item_id OR elementId(n) = $item_id
                    REMOVE n:`{old_label}`
                    SET n:`{label}`,
                        n += $props,
                        n.edited_at = datetime()
                    RETURN count(n) AS cnt
                    """,
                    item_id=item_id,
                    props=props,
                )
            else:
                result = await session.run(
                    f"""
                    MATCH (n)
                    WHERE n.uuid = $item_id OR elementId(n) = $item_id
                    SET n:`{label}`,
                        n += $props,
                        n.edited_at = datetime()
                    RETURN count(n) AS cnt
                    """,
                    item_id=item_id,
                    props=props,
                )
            count_record = await result.single()
            return bool(count_record and count_record["cnt"] > 0)

    async def update_relationship(
        self,
        item_id: str,
        from_identifier: str,
        to_identifier: str,
        rel_type: str,
        properties: dict,
    ) -> bool:
        _validate_label(rel_type, "relationship type")
        await self._ensure_driver()
        props = {k: v for k, v in properties.items() if v is not None}
        async with self._driver.session() as session:
            result = await session.run(
                f"""
                MATCH (old_from)-[r]->(old_to)
                WHERE elementId(r) = $item_id
                WITH r, properties(r) AS old_props
                MATCH (new_from)
                WHERE new_from.uuid = $from_identifier
                   OR elementId(new_from) = $from_identifier
                   OR new_from.name = $from_identifier
                MATCH (new_to)
                WHERE new_to.uuid = $to_identifier
                   OR elementId(new_to) = $to_identifier
                   OR new_to.name = $to_identifier
                CREATE (new_from)-[new_r:`{rel_type}`]->(new_to)
                SET new_r = old_props,
                    new_r += $props,
                    new_r.edited_at = datetime()
                DELETE r
                RETURN count(new_r) AS cnt
                """,
                item_id=item_id,
                from_identifier=from_identifier,
                to_identifier=to_identifier,
                props=props,
            )
            record = await result.single()
            return bool(record and record["cnt"] > 0)

    async def merge_entities(self, source_id: str, target_id: str, properties: dict) -> bool:
        await self._ensure_driver()
        props = {k: v for k, v in properties.items() if v is not None}
        async with self._driver.session() as session:
            result = await session.run(
                """
                MATCH (source)
                WHERE source.uuid = $source_id OR elementId(source) = $source_id OR source.name = $source_id
                MATCH (target)
                WHERE target.uuid = $target_id OR elementId(target) = $target_id OR target.name = $target_id
                WITH source, target,
                     coalesce(target.source_doc_ids, []) +
                     coalesce(source.source_doc_ids, []) +
                     CASE WHEN source.source_doc_id IS NULL OR source.source_doc_id = '' THEN [] ELSE [source.source_doc_id] END AS raw_docs,
                     coalesce(target.aliases, []) +
                     coalesce(source.aliases, []) +
                     CASE WHEN source.name IS NULL OR source.name = target.name THEN [] ELSE [source.name] END AS raw_aliases
                WITH source, target,
                     reduce(docs = [], doc IN raw_docs |
                       CASE WHEN doc IS NULL OR doc = '' OR doc IN docs THEN docs ELSE docs + doc END
                     ) AS merged_docs,
                     reduce(aliases = [], alias IN raw_aliases |
                       CASE WHEN alias IS NULL OR alias = '' OR alias IN aliases THEN aliases ELSE aliases + alias END
                     ) AS merged_aliases
                SET target += $props,
                    target.source_doc_ids = merged_docs,
                    target.source_count = size(merged_docs),
                    target.aliases = merged_aliases,
                    target.edited_at = datetime(),
                    source.review_status = 'rejected',
                    source.review_note = 'merged_into:' + coalesce(target.uuid, elementId(target)),
                    source.merged_into = coalesce(target.uuid, elementId(target)),
                    source.merged_at = datetime()
                WITH source
                OPTIONAL MATCH (source)-[r]-()
                SET r.review_status = 'rejected',
                    r.review_note = 'source entity merged'
                RETURN count(source) AS cnt
                """,
                source_id=source_id,
                target_id=target_id,
                props=props,
            )
            record = await result.single()
            return bool(record and record["cnt"] > 0)
