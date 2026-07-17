from __future__ import annotations

from typing import Literal

from .models import CommandError, CommandTarget

ErrorCategory = Literal[
    "configuration",
    "selector",
    "authentication",
    "permission",
    "network",
    "api",
    "validation",
]


class YxLlmError(Exception):
    def __init__(
        self,
        message: str,
        *,
        category: ErrorCategory,
        command: str,
        target: CommandTarget | None = None,
        next_commands: list[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.category: ErrorCategory = category
        self.command = command
        self.target = target
        self.next_commands = next_commands or []

    def to_command_error(self) -> CommandError:
        return CommandError(
            error=self.message,
            category=self.category,
            command=self.command,
            target=self.target,
            next_commands=self.next_commands,
        )


class MissingConfigError(YxLlmError):
    def __init__(self, missing: list[str], *, command: str) -> None:
        self.missing = missing
        super().__init__(
            "missing required Yunxiao configuration: " + ", ".join(missing),
            category="configuration",
            command=command,
            next_commands=[f"export {key}='<value>'" for key in missing] + ["yx-llm doctor"],
        )
