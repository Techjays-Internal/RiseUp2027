from dataclasses import dataclass


@dataclass
class ToolResult:
    content: str
    is_error: bool = False

    def as_text(self) -> str:
        return f"ERROR: {self.content}" if self.is_error else self.content
