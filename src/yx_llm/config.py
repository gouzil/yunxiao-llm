from __future__ import annotations

import json
import re
import subprocess
from typing import Any

from .errors import ErrorCategory, YxLlmError


def run_yunxiao(
    args: list[str],
    *,
    command: str,
    parse_json: bool = True,
    allow_empty: bool = False,
) -> Any:
    argv = ["yunxiao", *args]
    try:
        result = subprocess.run(argv, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise YxLlmError(
            "yunxiao CLI is required; install gouzil/yunxiao-cli",
            category="configuration",
            command=command,
            next_commands=[
                "go install github.com/gouzil/yunxiao-cli/cmd/yunxiao@latest",
                "yunxiao auth login",
            ],
        ) from exc

    if result.returncode:
        detail = _redact(result.stderr.strip()) or f"exit status {result.returncode}"
        category = _error_category(detail)
        raise YxLlmError(
            f"yunxiao CLI failed: {detail}",
            category=category,
            command=command,
            next_commands=["yunxiao auth login"] if category == "authentication" else None,
        )

    output = result.stdout.strip()
    if not output:
        if allow_empty:
            return None
        raise YxLlmError("yunxiao CLI returned empty output", category="api", command=command)
    if not parse_json:
        return output
    try:
        return json.loads(output)
    except json.JSONDecodeError as exc:
        raise YxLlmError(
            "yunxiao CLI returned invalid JSON", category="api", command=command
        ) from exc


def _error_category(detail: str) -> ErrorCategory:
    lowered = detail.lower()
    if any(word in lowered for word in ("403", "forbidden", "permission", "权限")):
        return "permission"
    if re.search(r"\bauth(?:entication)?\b", lowered) or any(
        word in lowered
        for word in ("401", "login", "unauthorized", "invalidtoken", "未登录", "认证")
    ):
        return "authentication"
    if any(
        word in lowered
        for word in (
            "network",
            "timeout",
            "connection",
            "dial tcp",
            "no such host",
            "deadline exceeded",
            "网络",
        )
    ):
        return "network"
    return "api"


def _redact(detail: str) -> str:
    detail = re.sub(
        r'(?i)(["\'](?:x-yunxiao-token|access_?token|token|authorization|password)["\'])'
        r'(\s*:\s*["\'])[^"\']*',
        r"\1\2<redacted>",
        detail,
    )
    detail = re.sub(r"(?i)\bbearer\s+\S+", "Bearer <redacted>", detail)
    detail = re.sub(
        r"(?i)\b(access_?token|token|authorization|password)\b\s*[:=]\s*\S+",
        r"\1=<redacted>",
        detail,
    )
    # Keep recovery links separate from the bounded diagnostic on partial uploads.
    links = []
    diagnostics = []
    for line in detail.splitlines():
        if re.fullmatch(r"Image already committed: https?://\S+", line):
            links.append(line)
        else:
            diagnostics.append(line)
    return "\n".join([*links, "\n".join(diagnostics)[:300]])
