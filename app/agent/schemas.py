"""Input schemas for every tool (Week 2, Tuesday: "validate tool inputs against a schema").

The model's tool arguments are checked against these Pydantic models BEFORE the
tool runs. A bad argument never reaches the database. The model gets a short
message saying which field is wrong and how to fix it (see `tool_error_message`).

Rules are kept loose enough for real chat ("Arjun", "E004", "Spring Boot") and
strict enough to stop nonsense: empty names, 500-character strings, symbols
that no name contains, empty course lists, unknown course categories.
"""
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

# A person: a name ("Arjun Mehta", "D'Souza", "Anne-Marie") or a code ("E004").
NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9 .'\-]*$"
EmployeeRef = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80,
                                               pattern=NAME_PATTERN)]
OptionalEmployeeRef = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80,
                                                       pattern=r"^$|" + NAME_PATTERN)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)]
CourseRef = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]

CATEGORIES = ("Compliance", "Engineering", "Technical", "Quality", "DevOps", "Leadership", "Elective")


def _category(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    for c in CATEGORIES:
        if c.lower() == value.lower():
            return c
    raise ValueError(f"must be one of {', '.join(CATEGORIES)} (or empty for all)")


def _email(value: str) -> str:
    value = value.strip()
    if value and ("@" not in value or "." not in value.split("@")[-1] or " " in value):
        raise ValueError("must be a valid email address like name@example.com, or empty")
    return value


# No Field descriptions on purpose: the tool docstrings (Args:) already explain each
# argument to the model, and repeating them here cost ~870 extra tokens per model call.
class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # an invented argument is an error, not silently ignored


class SearchEmployeesInput(_Strict):
    query: ShortText = ""
    department: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = ""
    page: int = Field(1, ge=1, le=1000)
    page_size: int = Field(25, ge=1, le=50)


class EmployeeInput(_Strict):
    employee: EmployeeRef = ...


class OptionalEmployeeInput(_Strict):
    employee: OptionalEmployeeRef = ""


class CreateEmployeeInput(_Strict):
    # Empty is allowed here on purpose: the service reports which required fields are missing.
    full_name: OptionalEmployeeRef = ""
    designation: ShortText = ""
    department: ShortText = ""
    manager_name: OptionalEmployeeRef = ""
    email: Annotated[str, AfterValidator(_email)] = ""


class UpdateEmployeeInput(_Strict):
    employee: EmployeeRef = ...
    designation: ShortText = ""
    department: ShortText = ""
    manager_name: OptionalEmployeeRef = ""
    email: Annotated[str, AfterValidator(_email)] = ""

    @model_validator(mode="after")
    def _something_changes(self):
        if not any((self.designation, self.department, self.manager_name, self.email)):
            raise ValueError("give at least one field to change (designation, department, manager_name or email)")
        return self


class ListCoursesInput(_Strict):
    category: Annotated[str, AfterValidator(_category)] = ""


class AssignCoursesInput(_Strict):
    employee: EmployeeRef = ...
    course_names_or_codes: list[CourseRef] = Field(min_length=1, max_length=10)


class NoInput(_Strict):
    pass


def tool_error_message(e: Exception) -> str:
    """ToolNode calls this when a tool call fails BEFORE the tool runs (bad arguments).
    Turns a Pydantic error into one line per field that the model can act on."""
    from langgraph.prebuilt.tool_node import ToolInvocationError
    if not isinstance(e, ToolInvocationError):
        raise e  # real crashes are handled inside the tools (tools._safe)
    source = e.source
    parts = []
    for err in getattr(source, "errors", lambda: [])():
        field = ".".join(str(x) for x in err.get("loc", ())) or "arguments"
        msg = err.get("msg", "invalid").replace("Value error, ", "")
        if err.get("type") == "string_pattern_mismatch":
            msg = "contains characters a name or code cannot have"
        elif err.get("type") == "extra_forbidden":
            msg = "is not an argument of this tool"
        parts.append(f"{field}: {msg}")
    detail = "; ".join(parts) or str(source)
    return (f"ERROR (invalid arguments for {e.tool_name}): {detail}. Nothing was run. "
            "Fix the arguments and call the tool again, or ask the user for the missing information.")
