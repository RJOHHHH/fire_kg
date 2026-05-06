"""Transcript statement extraction and comparison service."""

import re
import uuid
from collections import defaultdict

from app.core.transcript_store import TranscriptStore


TIME_RE = re.compile(
    r"(\d{1,2}[:：]\d{2}|\d{1,2}点(?:\d{1,2}分)?|凌晨|早上|上午|中午|下午|傍晚|晚上|当晚|事发前|事发后|起火前|起火后|爆炸前|爆炸后)"
)
SURNAME_CHARS = "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳鲍史唐费廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟平黄和穆萧尹"
PERSON_RE = re.compile(rf"([{SURNAME_CHARS}][\u4e00-\u9fa5]?某|[\u4e00-\u9fa5]{{2,4}}(?:师傅|经理|主任|老板|员工|保安|工人))")

LOCATION_TERMS = [
    "仓库东门", "仓库西门", "仓库门口", "仓库", "车间", "厨房", "配电室", "办公室",
    "液化气瓶旁", "气瓶间", "现场", "楼道", "院内", "屋内", "门口", "东门", "西门",
]

OBJECT_TERMS = [
    "液化石油气", "液化气瓶", "液化气", "LPG", "燃气阀门", "阀门", "气瓶",
    "电线", "插排", "配电箱", "开关", "打火机", "烟头", "焊机", "焊条",
    "油桶", "汽油", "柴油", "明火", "电火花", "火光", "烟雾", "异味", "煤气味",
]

ACTION_ALIASES = {
    "进入": ["进入", "进去", "到过", "来到", "在"],
    "离开": ["离开", "走出", "出去", "离去", "走了"],
    "打开": ["打开", "开启", "拧开"],
    "关闭": ["关闭", "关掉", "拧紧"],
    "操作": ["操作", "动过", "碰过", "检查", "维修", "搬动"],
    "动火": ["动火", "焊接", "电焊", "切割", "使用明火"],
    "吸烟": ["吸烟", "抽烟", "点烟"],
    "闻到": ["闻到", "闻见", "有味", "异味", "煤气味", "液化气味"],
    "看到": ["看到", "看见", "发现"],
    "听到": ["听到", "听见", "响声", "爆炸声"],
    "使用": ["使用", "插上", "通电", "充电"],
}

NEGATIVE_TERMS = ["没有", "没", "未", "并未", "否认", "不曾", "没看到", "没闻到", "没听到"]
LOW_CERTAINTY_TERMS = ["大概", "左右", "好像", "可能", "应该", "记不清", "不确定", "约"]
RISKY_ACTIONS = {"打开", "操作", "动火", "吸烟", "使用", "进入", "离开"}
RISKY_OBJECTS = {"液化石油气", "液化气瓶", "液化气", "LPG", "燃气阀门", "阀门", "气瓶", "电线", "插排", "配电箱", "焊机", "明火", "电火花"}


class TranscriptService:
    def __init__(self, store: TranscriptStore):
        self._store = store

    async def create_transcript(
        self,
        title: str,
        person_name: str,
        role: str,
        transcript_time: str,
        case_id: str,
        text: str,
    ) -> dict:
        clean_title = title.strip()
        clean_text = text.strip()
        if not clean_title:
            raise ValueError("笔录标题不能为空")
        if not clean_text:
            raise ValueError("笔录内容不能为空")
        statements = self.extract_statements(clean_text, speaker=person_name.strip() or clean_title)
        return await self._store.create_transcript(
            {
                "title": clean_title,
                "person_name": person_name.strip(),
                "role": role.strip(),
                "transcript_time": transcript_time.strip(),
                "case_id": case_id.strip(),
                "text": clean_text,
            },
            statements,
        )

    async def list_transcripts(self, limit: int = 100) -> list[dict]:
        return await self._store.list_transcripts(limit=limit)

    async def get_transcript(self, transcript_id: str) -> dict | None:
        return await self._store.get_transcript(transcript_id)

    async def get_statements(self, transcript_id: str) -> list[dict]:
        return await self._store.get_statements([transcript_id])

    async def delete_transcript(self, transcript_id: str) -> bool:
        return await self._store.delete_transcript(transcript_id)

    async def compare(self, transcript_ids: list[str]) -> dict:
        clean_ids = [item.strip() for item in transcript_ids if item.strip()]
        if len(clean_ids) < 2:
            raise ValueError("至少选择两份笔录进行对比")
        statements = await self._store.get_statements(clean_ids)
        conflicts = self._detect_conflicts(statements)
        timeline = self._build_timeline(statements)
        matrix = self._build_matrix(statements)
        return {
            "transcript_ids": clean_ids,
            "statement_count": len(statements),
            "conflict_count": len(conflicts),
            "conflicts": conflicts,
            "timeline": timeline,
            "matrix": matrix,
            "report_markdown": self._build_report(conflicts, timeline, matrix),
        }

    def extract_statements(self, text: str, speaker: str = "") -> list[dict]:
        sentences = [
            item.strip()
            for item in re.split(r"[。！？!?；;\n]+", text)
            if len(item.strip()) >= 5
        ]
        statements: list[dict] = []
        for sentence in sentences:
            action = self._extract_action(sentence)
            obj = self._extract_object(sentence)
            time_text = self._extract_time(sentence)
            location = self._extract_location(sentence)
            if not any([action, obj, time_text, location]):
                continue
            subject = self._extract_subject(sentence, speaker)
            statements.append({
                "speaker": speaker,
                "statement_type": self._statement_type(sentence, action),
                "time_text": time_text,
                "normalized_time": self._normalize_time(time_text),
                "location": location,
                "subject": subject,
                "action": action,
                "object": obj,
                "polarity": "negated" if self._has_any(sentence, NEGATIVE_TERMS) else "affirmed",
                "certainty": "low" if self._has_any(sentence, LOW_CERTAINTY_TERMS) else "high",
                "evidence_text": sentence,
            })
        return statements

    def _detect_conflicts(self, statements: list[dict]) -> list[dict]:
        conflicts: list[dict] = []
        seen: set[tuple[str, str, str]] = set()
        for i, left in enumerate(statements):
            for right in statements[i + 1:]:
                if left["transcript_id"] == right["transcript_id"]:
                    continue
                conflict = self._compare_pair(left, right)
                if not conflict:
                    continue
                key = tuple(sorted([left["id"], right["id"]])) + (conflict["conflict_type"],)
                if key in seen:
                    continue
                seen.add(key)
                conflicts.append(conflict)
        severity_order = {"high": 0, "medium": 1, "low": 2}
        return sorted(conflicts, key=lambda item: severity_order.get(item["severity"], 9))

    def _compare_pair(self, left: dict, right: dict) -> dict | None:
        if not self._is_related(left, right):
            return None

        if self._same_core(left, right) and left["polarity"] != right["polarity"]:
            return self._conflict("行为/状态否认冲突", self._severity(left, right), left, right)

        if self._same_subject_action(left, right) and left.get("normalized_time") is not None and right.get("normalized_time") is not None:
            diff = abs(left["normalized_time"] - right["normalized_time"])
            if diff >= 10:
                return self._conflict("时间线冲突", "high" if diff >= 15 else "medium", left, right)

        if self._same_subject_action(left, right) and left.get("location") and right.get("location") and left["location"] != right["location"]:
            return self._conflict("地点冲突", "medium", left, right)

        if left.get("object") == right.get("object") and {left.get("action"), right.get("action")} in [{"打开", "关闭"}, {"进入", "离开"}]:
            return self._conflict("物品/状态冲突", "high", left, right)

        if left.get("action") in {"闻到", "看到", "听到"} and left.get("action") == right.get("action") and left["polarity"] != right["polarity"]:
            return self._conflict("感知差异", "low", left, right)

        return None

    def _conflict(self, conflict_type: str, severity: str, left: dict, right: dict) -> dict:
        return {
            "id": uuid.uuid4().hex[:12],
            "conflict_type": conflict_type,
            "severity": severity,
            "statement_a": left,
            "statement_b": right,
            "explanation": self._explain(conflict_type, left, right),
            "follow_up_questions": self._follow_up(conflict_type, left, right),
        }

    def _is_related(self, left: dict, right: dict) -> bool:
        shared = 0
        for key in ("subject", "action", "object", "location"):
            if left.get(key) and right.get(key) and left.get(key) == right.get(key):
                shared += 1
        if left.get("action") in {"闻到", "看到", "听到"} and left.get("action") == right.get("action"):
            shared += 1
        return shared >= 1 and bool(left.get("action") or right.get("action") or left.get("object") or right.get("object"))

    def _same_core(self, left: dict, right: dict) -> bool:
        return (
            bool(left.get("action") and right.get("action") and left["action"] == right["action"])
            and bool(left.get("object") and right.get("object") and left["object"] == right["object"])
        ) or self._same_subject_action(left, right)

    def _same_subject_action(self, left: dict, right: dict) -> bool:
        return bool(left.get("subject") and right.get("subject") and left["subject"] == right["subject"] and left.get("action") == right.get("action"))

    def _severity(self, left: dict, right: dict) -> str:
        if left.get("action") in RISKY_ACTIONS or right.get("action") in RISKY_ACTIONS:
            return "high"
        if left.get("object") in RISKY_OBJECTS or right.get("object") in RISKY_OBJECTS:
            return "high"
        return "medium"

    def _build_timeline(self, statements: list[dict]) -> list[dict]:
        items = []
        for item in statements:
            if not item.get("time_text"):
                continue
            items.append({
                "transcript_id": item["transcript_id"],
                "speaker": item.get("speaker", ""),
                "time_text": item.get("time_text", ""),
                "normalized_time": item.get("normalized_time"),
                "action": item.get("action", ""),
                "object": item.get("object", ""),
                "location": item.get("location", ""),
                "evidence_text": item.get("evidence_text", ""),
            })
        return sorted(items, key=lambda x: (x["normalized_time"] is None, x["normalized_time"] or 99999))

    def _build_matrix(self, statements: list[dict]) -> list[dict]:
        rows: dict[tuple[str, str], dict] = {}
        for item in statements:
            key = (item.get("speaker", ""), item["transcript_id"])
            row = rows.setdefault(key, {
                "speaker": item.get("speaker", ""),
                "transcript_id": item["transcript_id"],
                "actions": defaultdict(int),
                "risky_objects": set(),
            })
            action = item.get("action") or "其他陈述"
            row["actions"][action] += 1
            if item.get("object") in RISKY_OBJECTS:
                row["risky_objects"].add(item["object"])
        return [
            {
                "speaker": row["speaker"],
                "transcript_id": row["transcript_id"],
                "actions": dict(row["actions"]),
                "risky_objects": sorted(row["risky_objects"]),
            }
            for row in rows.values()
        ]

    def _build_report(self, conflicts: list[dict], timeline: list[dict], matrix: list[dict]) -> str:
        lines = ["# 笔录对比报告", "", f"- 冲突点数量：{len(conflicts)}", f"- 时间线陈述：{len(timeline)}", ""]
        lines.append("## 重点冲突")
        if not conflicts:
            lines.append("- 未发现明确规则冲突，建议继续人工核对关键事实。")
        for index, conflict in enumerate(conflicts, 1):
            lines.extend([
                f"### {index}. {conflict['conflict_type']}（{self._severity_label(conflict['severity'])}）",
                "",
                f"- 陈述 A：{conflict['statement_a']['evidence_text']}",
                f"- 陈述 B：{conflict['statement_b']['evidence_text']}",
                f"- 分析：{conflict['explanation']}",
                "- 建议追问：",
                *[f"  - {question}" for question in conflict["follow_up_questions"]],
                "",
            ])
        lines.extend(["## 时间线", ""])
        for item in timeline[:30]:
            lines.append(f"- {item['time_text']}｜{item['speaker']}｜{item['action']} {item['object']}｜{item['evidence_text']}")
        lines.extend(["", "## 人物行为矩阵", ""])
        for row in matrix:
            action_text = "，".join(f"{name}:{count}" for name, count in row["actions"].items())
            lines.append(f"- {row['speaker']}：{action_text}")
        return "\n".join(lines).strip() + "\n"

    def _explain(self, conflict_type: str, left: dict, right: dict) -> str:
        if conflict_type == "时间线冲突":
            return f"两条陈述指向同一主体/行为，但时间分别为“{left.get('time_text')}”和“{right.get('time_text')}”。"
        if conflict_type == "地点冲突":
            return f"两条陈述指向同一主体/行为，但地点分别为“{left.get('location')}”和“{right.get('location')}”。"
        if conflict_type == "感知差异":
            return "两条陈述对同类感知事实存在肯定/否定差异，需结合位置、时间、风向或视线条件核验。"
        return "两条陈述围绕同一行为、物品或状态出现肯定/否定或状态相反。"

    def _follow_up(self, conflict_type: str, left: dict, right: dict) -> list[str]:
        subject = left.get("subject") or right.get("subject") or "相关人员"
        obj = left.get("object") or right.get("object") or "相关对象"
        if conflict_type == "时间线冲突":
            return [
                f"请{subject}明确具体时间依据，例如监控、门禁、通话记录或同行人员。",
                "两名陈述人当时所在位置、观察距离和时间来源分别是什么？",
                "是否存在第三方客观材料可以校验该时间点？",
            ]
        if conflict_type == "地点冲突":
            return [
                f"请核实{subject}当时的具体位置、移动路线和停留时长。",
                "是否有监控、门禁、现场人员或照片可以确认地点？",
            ]
        if conflict_type == "感知差异":
            return [
                f"请分别确认两名陈述人与{obj}的距离、方向、遮挡和风向条件。",
                "感知发生的准确时间点是否一致？",
            ]
        return [
            f"请围绕{obj}追问是否接触、操作、看到或听到相关情况。",
            "第一次陈述和后续陈述是否有遗漏、补充或表达不清？",
            "是否存在现场勘验、物证、监控等客观材料可以印证？",
        ]

    def _extract_time(self, sentence: str) -> str:
        match = TIME_RE.search(sentence)
        return match.group(1) if match else ""

    def _normalize_time(self, time_text: str) -> int | None:
        if not time_text:
            return None
        match = re.search(r"(\d{1,2})[:：](\d{2})", time_text)
        if match:
            return int(match.group(1)) * 60 + int(match.group(2))
        match = re.search(r"(\d{1,2})点(?:(\d{1,2})分)?", time_text)
        if match:
            return int(match.group(1)) * 60 + int(match.group(2) or 0)
        fixed = {"凌晨": 180, "早上": 480, "上午": 540, "中午": 720, "下午": 900, "傍晚": 1080, "晚上": 1200, "当晚": 1200}
        return fixed.get(time_text)

    def _extract_location(self, sentence: str) -> str:
        return self._first_match(sentence, LOCATION_TERMS)

    def _extract_object(self, sentence: str) -> str:
        return self._first_match(sentence, OBJECT_TERMS)

    def _extract_action(self, sentence: str) -> str:
        for canonical, aliases in ACTION_ALIASES.items():
            if self._has_any(sentence, aliases):
                return canonical
        return ""

    def _extract_subject(self, sentence: str, speaker: str) -> str:
        match = PERSON_RE.search(sentence)
        if match:
            return match.group(1)
        if "我" in sentence and speaker:
            return speaker
        return speaker

    def _statement_type(self, sentence: str, action: str) -> str:
        if action in {"闻到", "看到", "听到"}:
            return "perception"
        if self._has_any(sentence, NEGATIVE_TERMS):
            return "denial"
        if action in {"打开", "关闭", "操作", "使用"}:
            return "object_state"
        if action:
            return "action"
        return "fact"

    def _first_match(self, sentence: str, terms: list[str]) -> str:
        for term in terms:
            if term in sentence:
                return term
        return ""

    def _has_any(self, sentence: str, terms: list[str]) -> bool:
        return any(term in sentence for term in terms)

    def _severity_label(self, severity: str) -> str:
        return {"high": "高", "medium": "中", "low": "低"}.get(severity, severity)
