from __future__ import annotations

import json
import subprocess
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from typer.testing import CliRunner

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures"
CLOCK = "2026-05-31T02:00:00Z"
REPO = "platform/42"
MR = ["128", "--repo", REPO]


def fixture(name: str):
    return json.loads((FIXTURES / name).read_text())


class Replay:
    """Intercept the actual CLI's calls to yunxiao with repeatable fixture responses."""

    def __init__(self, *, responses=None):
        self.responses = responses or {}
        self.calls: list[list[str]] = []
        self.inputs: list[str | bytes | None] = []

    def run(self, argv, **kwargs):
        self.calls.append(list(argv))
        self.inputs.append(kwargs.get("input"))
        if argv[:2] == ["yunxiao", "mr"]:
            command = argv[2]
            if argv[-1] == "--help" and (
                command + ".help" in self.responses or command + ".native" in self.responses
            ):
                return subprocess.CompletedProcess(argv, 0, f"yunxiao mr {command} <mr>", "")
            key = command + ".native"
            if key not in self.responses:
                return subprocess.CompletedProcess(
                    argv, 1, "", f'unknown command "{command}" for "mr"'
                )
            response = self.responses[key]
            if callable(response):
                response = response(argv, kwargs.get("input"))
            if isinstance(response, subprocess.CompletedProcess):
                return response
            return subprocess.CompletedProcess(argv, 0, json.dumps(response), "")
        if argv[:2] != ["yunxiao", "api"]:
            raise AssertionError(f"unexpected host command: {argv[:4]}")
        method, url = argv[2:4]
        path = urlsplit(url).path
        query = parse_qs(urlsplit(url).query)
        body = json.loads(argv[argv.index("--body") + 1]) if "--body" in argv else {}
        name = next(
            (
                name
                for suffix, name in (
                    ("/comments/list", "comments.json"),
                    ("/diffs/patches", "patchsets.json"),
                    ("/diffs/changeTree", "change_tree.json"),
                    ("/statuses", "statuses.json"),
                    ("/compares", "compare.json"),
                    ("/runs/10086", "flow_run.json"),
                    ("/changeRequests/128", "mr_detail.json"),
                )
                if path.endswith(suffix)
            ),
            None,
        )
        if name is None:
            raise AssertionError(f"unexpected API request: {method} {path}")
        response = self.responses[name] if name in self.responses else fixture(name)
        if callable(response):
            response = response(query, body)
        return subprocess.CompletedProcess(argv, 0, json.dumps(deepcopy(response)), "")

    def invoke(self, args, *, input_text=None):
        from yx_llm import cli, config, service

        with (
            patch.object(config.subprocess, "run", self.run),
            patch.object(service, "now_iso", lambda: CLOCK),
        ):
            return CliRunner().invoke(cli.app, args, input=input_text)
