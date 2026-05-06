from app.services.planner_service import GoalPlannerService


def test_planner_routes_fire_origin_questions():
    planner = GoalPlannerService()
    plan = planner.plan("请判断这起火灾的起火点在哪里？")

    assert plan.route == "fire_origin"
    assert plan.task_type == "起火点判断"
    assert any(step.title == "检验假设" for step in plan.steps)
    assert any("起火点" in query for query in plan.search_queries)
    assert len(plan.evidence_checks) >= 5


def test_planner_routes_transcript_questions():
    planner = GoalPlannerService()
    plan = planner.plan("帮我对两份询问笔录做对比，找出冲突点")

    assert plan.route == "transcript_compare"
    assert plan.task_type == "笔录对比"
    assert any(step.title == "识别冲突" for step in plan.steps)
    assert any("笔录" in query for query in plan.search_queries)


def test_planner_defaults_to_general_qa():
    planner = GoalPlannerService()
    plan = planner.plan("这份规范的适用范围是什么？")

    assert plan.route == "general_qa"
    assert plan.task_type == "知识问答"
    assert plan.search_queries == ["这份规范的适用范围是什么？"]
