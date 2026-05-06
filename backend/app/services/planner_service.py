from __future__ import annotations

from app.models.agent import EvidenceCheck, GoalPlan, PlanStep


FIRE_ORIGIN_KEYWORDS = [
    "起火点",
    "起火部位",
    "起火区域",
    "起火原因",
    "判断起火",
    "火灾调查",
    "火源",
    "火灾痕迹",
    "炭化深度",
    "电弧",
    "熔珠",
    "通风影响",
]

TRANSCRIPT_KEYWORDS = [
    "笔录",
    "询问",
    "对比",
    "冲突",
    "陈述",
    "证言",
    "追问",
]


class GoalPlannerService:
    """把自然语言问题拆成可执行的调查计划。"""

    def plan(self, question: str, case_facts: str = "") -> GoalPlan:
        seed_text = self._seed_text(question, case_facts)
        if self._contains_any(seed_text, FIRE_ORIGIN_KEYWORDS):
            return self._build_fire_origin_plan(seed_text, case_facts)
        if self._contains_any(seed_text, TRANSCRIPT_KEYWORDS):
            return self._build_transcript_plan(seed_text, case_facts)
        return self._build_general_plan(seed_text, case_facts)

    def _build_fire_origin_plan(self, seed_text: str, case_facts: str) -> GoalPlan:
        return GoalPlan(
            route="fire_origin",
            task_type="起火点判断",
            objective="判断起火区域，证据充分时进一步缩小到起火点",
            summary=(
                "先明确调查目标，再补齐现场、系统和证人数据；"
                "随后按火灾痕迹、通风影响、时间线和矢量传播分析，"
                "建立并检验多个起火假设，最终只输出起火区域、起火点或证据不足。"
            ),
            priority_sources=[
                "现场勘验照片/视频",
                "火后状态记录",
                "起火前状态资料",
                "电气/燃气/消防/安防系统数据",
                "证人笔录",
                "知识图谱与历史案例",
            ],
            search_queries=[
                f"{seed_text} 起火点 起火区域 现场痕迹 通风影响",
                f"{seed_text} 火灾痕迹 炭化深度 电弧 熔珠",
                f"{seed_text} 起火前状态 照片 视频 笔录 监控",
            ],
            steps=[
                PlanStep(
                    id="clarify_goal",
                    title="明确调查问题",
                    purpose="把问题限定为起火区域还是起火点，并记录当前证据边界。",
                    inputs=["用户问题", "案件概述"],
                    outputs=["调查目标", "输出边界"],
                    decision_gate="是否已经明确是判断起火区域还是进一步缩小到起火点。",
                ),
                PlanStep(
                    id="collect_data",
                    title="收集数据",
                    purpose="补齐现场、火后、起火前、系统和证人五类数据。",
                    inputs=["现场照片/视频", "勘验笔录", "系统日志", "证人陈述"],
                    outputs=["可分析证据清单"],
                    decision_gate="是否已经有足够证据支撑痕迹分析。",
                ),
                PlanStep(
                    id="analyze_data",
                    title="分析数据",
                    purpose="识别火灾痕迹、通风影响、时间线、热矢量和电弧线索。",
                    inputs=["痕迹证据", "系统数据", "证人陈述"],
                    outputs=["候选起火区域", "矛盾证据列表"],
                    decision_gate="是否能从证据中识别出候选区域而不是直接下结论。",
                ),
                PlanStep(
                    id="build_hypothesis",
                    title="建立假设",
                    purpose="围绕每个合理起火部位建立工作假设和替代假设。",
                    inputs=["候选区域", "冲突证据"],
                    outputs=["工作假设", "替代假设"],
                    decision_gate="是否保留了所有合理解释，而不是只剩一个先验判断。",
                ),
                PlanStep(
                    id="test_hypothesis",
                    title="检验假设",
                    purpose="逐项验证点火源、损伤一致性、时间线一致性和矛盾解释。",
                    inputs=["工作假设", "替代假设", "全部证据"],
                    outputs=["通过/未通过的假设"],
                    decision_gate="是否还有假设无法解释全部数据。",
                ),
                PlanStep(
                    id="final_conclusion",
                    title="形成结论",
                    purpose="只在证据充分时输出起火点，否则停留在起火区域或证据不足。",
                    inputs=["通过检验的假设"],
                    outputs=["起火区域/起火点/证据不足"],
                    decision_gate="是否满足缩小到起火点的条件。",
                ),
            ],
            evidence_checks=[
                EvidenceCheck(
                    category="基本现场数据",
                    items=["建筑位置", "结构", "用途", "占用状态", "周边环境"],
                    why="用于理解火灾发生的空间和暴露条件。",
                ),
                EvidenceCheck(
                    category="初始现场评估",
                    items=["安全状态", "火灾范围", "轻重损区", "重点检查区域"],
                    why="用于判断勘验优先级和早期痕迹所在区域。",
                ),
                EvidenceCheck(
                    category="火后状态记录",
                    items=["外部排烟排火", "内部损伤", "开口状态", "全面燃烧区域"],
                    why="用于识别烧损形态是否可由通风或蔓延解释。",
                ),
                EvidenceCheck(
                    category="现场剥离与复原",
                    items=["分层清理", "同步记录", "复原起火前位置"],
                    why="用于恢复原始位置关系，避免重烧损掩盖起源。",
                ),
                EvidenceCheck(
                    category="起火前状态",
                    items=["照片", "视频", "平面图", "物品位置", "消防资料"],
                    why="用于对照火前火后差异和可燃物布局。",
                ),
                EvidenceCheck(
                    category="系统数据",
                    items=["电气", "HVAC", "燃气", "液体燃料", "消防", "安防", "监控"],
                    why="用于验证是否存在可定位的系统点火源或异常。",
                ),
                EvidenceCheck(
                    category="证人数据",
                    items=["视觉", "声音", "气味", "热感", "早期烟火位置变化"],
                    why="用于补充最早起火位置和蔓延顺序。",
                ),
            ],
            clarifying_questions=[
                "是否有现场勘验照片、视频、测量图或完整笔录？",
                "是否掌握起火前状态、物品摆放和系统运行数据？",
                "是否有证人关于最早烟、火、味道或声响位置的描述？",
            ],
            stop_conditions=[
                "不能把最重烧损处直接等同为起火点。",
                "能被通风解释的痕迹不能单独作为起火点证据。",
                "如果替代假设同样能解释全部数据，不能给出唯一结论。",
                "如果证据不足，结论应停留在起火区域或证据不足。",
            ],
            assumptions=[
                "当前判断只基于已提供材料和知识库证据，不额外补充未经验证的现场事实。",
                "若缺少关键勘验资料，应先提示缺口，再给出最保守结论。",
            ],
            confidence=0.98 if case_facts.strip() else 0.92,
        )

    def _build_transcript_plan(self, seed_text: str, case_facts: str) -> GoalPlan:
        return GoalPlan(
            route="transcript_compare",
            task_type="笔录对比",
            objective="找出笔录之间的冲突点、时间线差异和需要追问的位置",
            summary=(
                "先抽取陈述，再对齐时间、地点、对象和行为；"
                "随后找出冲突、解释冲突，并生成追问建议。"
            ),
            priority_sources=[
                "询问笔录原文",
                "证人陈述",
                "监控/门禁/通话记录",
                "现场客观材料",
            ],
            search_queries=[
                f"{seed_text} 笔录对比 冲突 时间线",
                f"{seed_text} 证言 行为 地点 追问",
                f"{seed_text} 询问笔录 陈述 时间点",
            ],
            steps=[
                PlanStep(
                    id="extract_statements",
                    title="抽取陈述",
                    purpose="把笔录拆成可比较的时间、地点、行为、对象陈述。",
                    inputs=["笔录原文"],
                    outputs=["结构化陈述"],
                    decision_gate="是否已抽出足够陈述项进行比对。",
                ),
                PlanStep(
                    id="align_facts",
                    title="对齐事实",
                    purpose="按时间线、地点、对象和动作对齐不同笔录。",
                    inputs=["结构化陈述"],
                    outputs=["对齐后的事实矩阵"],
                    decision_gate="是否存在同一事实的不同描述。",
                ),
                PlanStep(
                    id="detect_conflicts",
                    title="识别冲突",
                    purpose="找出时间冲突、地点冲突、否认冲突和感知差异。",
                    inputs=["事实矩阵"],
                    outputs=["冲突列表"],
                    decision_gate="是否出现可解释的冲突点。",
                ),
                PlanStep(
                    id="generate_followups",
                    title="生成追问",
                    purpose="针对冲突生成可落地的追问问题。",
                    inputs=["冲突列表"],
                    outputs=["追问清单"],
                    decision_gate="是否能把冲突转化为进一步核实的问题。",
                ),
            ],
            clarifying_questions=[
                "是否需要同时纳入第三方证据，例如监控、门禁或通话记录？",
                "是否需要按同一案件的时间线统一比对多份笔录？",
            ],
            stop_conditions=[
                "至少需要两份笔录才可进行有效对比。",
                "若没有可比对的事实节点，应先补齐结构化陈述。",
            ],
            assumptions=[
                "笔录内容可被拆解为时间、地点、行为和对象等核心事实。",
            ],
            confidence=0.95 if case_facts.strip() else 0.9,
        )

    def _build_general_plan(self, seed_text: str, case_facts: str) -> GoalPlan:
        return GoalPlan(
            route="general_qa",
            task_type="知识问答",
            objective="围绕用户问题检索证据并组织可追溯回答",
            summary="先识别问题意图，再检索相关证据，最后组织答案并标注来源。",
            priority_sources=["知识库文档", "知识图谱", "历史问答"],
            search_queries=[seed_text],
            steps=[
                PlanStep(
                    id="understand_question",
                    title="理解问题",
                    purpose="明确用户要问的事实、规则或判断。",
                    outputs=["问题意图"],
                    decision_gate="是否能把问题转成可检索表达。",
                ),
                PlanStep(
                    id="retrieve_evidence",
                    title="检索证据",
                    purpose="召回与问题相关的文档片段和图谱证据。",
                    outputs=["证据集合"],
                    decision_gate="是否召回到足够的可引用证据。",
                ),
                PlanStep(
                    id="compose_answer",
                    title="组织答案",
                    purpose="基于证据形成简洁、可追溯的回答。",
                    outputs=["最终回答"],
                    decision_gate="是否已经可以给出带来源的结论。",
                ),
            ],
            stop_conditions=["证据不足时必须明确说明，不得编造结论。"],
            assumptions=["当前问题属于一般问答或综合检索问题。"],
            confidence=0.8 if case_facts.strip() else 0.7,
        )

    def _seed_text(self, question: str, case_facts: str) -> str:
        parts = [item.strip() for item in (question, case_facts) if item and item.strip()]
        return " | ".join(parts).strip()

    def _contains_any(self, text: str, keywords: list[str]) -> bool:
        return any(keyword in text for keyword in keywords)
