"""Agent flow tests with a scripted fake LLM: fast, free and deterministic.
They test OUR graph, tools, permissions and the confirm/resume step."""
import json
import uuid

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.types import Command
from sqlalchemy import select

from app.agent.graph import build_agent, run_config
from app.db.models import CourseAssignment, Employee
from app.db.session import session_scope
from app.security.auth import authenticate


class ScriptedLLM(BaseChatModel):
    """Returns pre-written replies in order. A reply is either text or (tool_name, args)."""
    script: list

    @property
    def _llm_type(self):
        return "scripted"

    def bind_tools(self, tools, **kw):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kw):
        step = self.script.pop(0)
        if isinstance(step, tuple):
            msg = AIMessage(content="", tool_calls=[{"name": step[0], "args": step[1],
                                                    "id": f"call_{uuid.uuid4().hex[:8]}"}])
        else:
            msg = AIMessage(content=step)
        return ChatResult(generations=[ChatGeneration(message=msg)])


def login(name):
    with session_scope() as s:
        return authenticate(s, name, "Demo@123")


def start(user, script):
    agent = build_agent(user, llm=ScriptedLLM(script=script))
    return agent, run_config(uuid.uuid4().hex)


def tool_results(state):
    return [m.content for m in state["messages"] if isinstance(m, ToolMessage)]


def test_hr_creates_employee_then_assigns_selected_courses(app_db):
    hr = login("hr.admin")
    agent, cfg = start(hr, [
        ("create_employee", {"full_name": "Raj Kumar", "designation": "Java Developer",
                             "department": "Engineering", "manager_name": "Priya"}),
        ("recommend_courses", {"employee": "Raj Kumar"}),
        ("assign_courses", {"employee": "Raj Kumar",
                            "course_names_or_codes": ["SEC101", "SPR201", "SQL101"]}),
        "Done! Raj Kumar was created and courses were assigned.",
    ])
    out = agent.invoke({"messages": [("user", "Add Raj Kumar, Java Developer, Engineering, manager Priya")]}, cfg)

    # 1) paused for confirmation, nothing saved yet
    pause = out["__interrupt__"][0].value
    assert pause["action"] == "create_employee" and pause["details"]["manager_name"] == "Priya Sharma"
    with session_scope() as s:
        assert not s.scalar(select(Employee).where(Employee.full_name == "Raj Kumar"))

    # 2) HR confirms -> created; agent recommends, then pauses on assignment
    out = agent.invoke(Command(resume={"approved": True}), cfg)
    pause = out["__interrupt__"][0].value
    assert pause["action"] == "assign_courses"
    assert [o["code"] for o in pause["options"]] == ["SEC101", "SPR201", "SQL101"]

    # 3) HR unticks SQL101 and confirms
    out = agent.invoke(Command(resume={"approved": True, "selected": ["SEC101", "SPR201"]}), cfg)
    assert out["messages"][-1].content.startswith("Done!")
    results = tool_results(out)
    assert '"CREATED"' in results[0]
    rec = json.loads(results[1])
    assert {"JAVA201", "SPR201", "SQL101"} <= {r["code"] for r in rec["recommended"]}
    with session_scope() as s:
        raj = s.scalar(select(Employee).where(Employee.full_name == "Raj Kumar"))
        assert raj.emp_code == "E010"
        codes = {a.course.code for a in s.scalars(select(CourseAssignment).where(CourseAssignment.employee_id == raj.id))}
        assert codes == {"SEC101", "SPR201"}


def test_cancel_saves_nothing(app_db):
    agent, cfg = start(login("hr.admin"), [
        ("create_employee", {"full_name": "Temp Person", "designation": "QA Engineer",
                             "department": "QA", "manager_name": "Suresh"}),
        "OK, cancelled.",
    ])
    agent.invoke({"messages": [("user", "add Temp Person, QA Engineer in QA, manager Suresh")]}, cfg)
    out = agent.invoke(Command(resume={"approved": False}), cfg)
    assert "CANCELLED" in tool_results(out)[0]
    with session_scope() as s:
        assert not s.scalar(select(Employee).where(Employee.full_name == "Temp Person"))


def test_missing_info_is_reported_back_without_pausing(app_db):
    agent, cfg = start(login("hr.admin"), [
        ("create_employee", {"full_name": "Raj Kumar", "designation": "Java Developer"}),
        "Which department and manager?",
    ])
    out = agent.invoke({"messages": [("user", "add Raj Kumar as Java Developer")]}, cfg)
    assert "__interrupt__" not in out
    assert "department" in tool_results(out)[0] and "manager_name" in tool_results(out)[0]


def test_manager_cannot_access_other_team_even_if_llm_tries(app_db):
    agent, cfg = start(login("priya"), [
        ("get_training_status", {"employee": "Lakshmi"}),
        ("assign_courses", {"employee": "Lakshmi", "course_names_or_codes": ["SQL101"]}),
        "Sorry, you can't access Lakshmi.",
    ])
    out = agent.invoke({"messages": [("user", "show Lakshmi's training and assign SQL")]}, cfg)
    r = tool_results(out)
    assert all(x.startswith("ERROR (not authorized)") for x in r)
    assert "__interrupt__" not in out


def test_manager_assigns_to_own_team(app_db):
    agent, cfg = start(login("priya"), [
        ("get_my_team", {}),
        ("assign_courses", {"employee": "Arjun", "course_names_or_codes": ["Spring Boot", "SQL"]}),
        "Assigned.",
    ])
    out = agent.invoke({"messages": [("user", "assign Spring Boot and SQL to Arjun")]}, cfg)
    team = json.loads(tool_results(out)[0])
    assert {t["full_name"] for t in team} == {"Arjun Mehta", "Divya Menon", "Karthik Raman", "Meera Pillai"}
    opts = [o["code"] for o in out["__interrupt__"][0].value["options"]]
    assert opts == ["SPR201", "SQL101"]
    out = agent.invoke(Command(resume={"approved": True, "selected": opts}), cfg)
    assert '"ASSIGNED"' in tool_results(out)[-1]


def test_employee_sees_only_own_training(app_db):
    agent, cfg = start(login("arjun"), [
        ("get_training_status", {}),
        ("get_training_status", {"employee": "Divya"}),
        "Here you go.",
    ])
    out = agent.invoke({"messages": [("user", "show my courses and Divya's")]}, cfg)
    mine, other = tool_results(out)
    assert json.loads(mine)["employee"] == "Arjun Mehta"
    assert other.startswith("ERROR (not authorized)")


def test_resume_cannot_inject_unoffered_courses(app_db):
    agent, cfg = start(login("priya"), [
        ("assign_courses", {"employee": "Arjun", "course_names_or_codes": ["SPR201"]}),
        "Done.",
    ])
    agent.invoke({"messages": [("user", "assign spring boot to arjun")]}, cfg)
    out = agent.invoke(Command(resume={"approved": True, "selected": ["SPR201", "K8S301"]}), cfg)
    res = json.loads(tool_results(out)[-1])
    assert [a["code"] for a in res["assigned"]] == ["SPR201"]


def test_hr_updates_employee_after_confirmation(app_db):
    agent, cfg = start(login("hr.admin"), [
        ("update_employee", {"employee": "Meera", "designation": "Senior DevOps Engineer"}),
        "Updated Meera's designation.",
    ])
    out = agent.invoke({"messages": [("user", "Change Meera's designation to Senior DevOps Engineer")]}, cfg)
    pause = out["__interrupt__"][0].value
    assert pause["action"] == "update_employee"
    assert pause["changes"] == [{"field": "designation", "old": "DevOps Engineer", "new": "Senior DevOps Engineer"}]
    with session_scope() as s:  # not saved before confirmation
        assert s.scalar(select(Employee.designation).where(Employee.emp_code == "E009")) == "DevOps Engineer"

    out = agent.invoke(Command(resume={"approved": True}), cfg)
    assert '"UPDATED"' in tool_results(out)[-1]
    with session_scope() as s:
        assert s.scalar(select(Employee.designation).where(Employee.emp_code == "E009")) == "Senior DevOps Engineer"


def test_update_cancel_and_non_hr_blocked(app_db):
    agent, cfg = start(login("hr.admin"), [
        ("update_employee", {"employee": "Meera", "department": "QA"}), "Cancelled."])
    agent.invoke({"messages": [("user", "move Meera to QA")]}, cfg)
    out = agent.invoke(Command(resume={"approved": False}), cfg)
    assert "CANCELLED" in tool_results(out)[-1]

    agent, cfg = start(login("priya"), [
        ("update_employee", {"employee": "Arjun", "designation": "CTO"}), "Sorry, not allowed."])
    out = agent.invoke({"messages": [("user", "make Arjun CTO")]}, cfg)
    # Week 2: managers no longer receive update_employee at all (tool-level access control);
    # the service-level check is still covered by tests/test_services.py (PermissionDenied).
    assert "__interrupt__" not in out and "update_employee is not a valid tool" in tool_results(out)[0]
    with session_scope() as s:
        meera, arjun = (s.scalar(select(Employee).where(Employee.emp_code == c)) for c in ("E009", "E004"))
        assert meera.department == "Engineering" and arjun.designation != "CTO"
