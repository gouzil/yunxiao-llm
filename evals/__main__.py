"""Run comparable offline MR evidence and reading-cost tasks."""

from __future__ import annotations

import argparse
import importlib
import io
import json
import os
import shlex
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .replay import CLOCK, FIXTURES, MR, Replay, fixture

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Case:
    name: str
    commands: list[list[str]]
    required: tuple[str, ...] = ()
    legacy_commands: list[list[str]] | None = None
    responses: dict[str, Any] = field(default_factory=dict)
    exit_codes: tuple[int, ...] = (0,)
    api_budget: int | None = None
    host_budget: int | None = None
    unique: tuple[str, ...] = ()
    event_pages: tuple[tuple[str, ...], ...] = ()


def _comments_for(roots):
    def collect(query, body):
        del query
        ids = set(body.get("commentBizIdList", []))
        resolved = body.get("resolved")
        selected = []
        for root in roots:
            pending = [root]
            found = set()
            while pending:
                node = pending.pop()
                found.add(node.get("commentBizId"))
                pending.extend(node.get("children", []))
            if ids and not ids & found:
                continue
            if resolved is not None and root.get("resolved") != resolved:
                continue
            selected.append(root)
        return selected

    return collect


def cases() -> list[Case]:
    old = {
        "commentBizId": "open-old",
        "commentType": "INLINE_COMMENT",
        "filePath": "orders.py",
        "lineNumber": 12,
        "patchsetBizId": "PS_OLD",
        "outdated": True,
        "state": "OPENED",
        "resolved": False,
        "commentTime": "2026-05-01T00:00:00Z",
        "content": "Check idempotency invariant.",
        "children": [
            {
                "commentBizId": "open-reply",
                "state": "OPENED",
                "commentTime": "2026-05-02T00:00:00Z",
                "content": "Need a regression test.",
            }
        ],
    }
    another = {
        "commentBizId": "another-root",
        "state": "OPENED",
        "resolved": False,
        "commentTime": "2026-05-03T00:00:00Z",
        "content": "Review a different condition.",
    }
    roots = [old, another]
    for index in range(75):
        roots.append(
            {
                "commentBizId": f"resolved-{index:02}",
                "state": "OPENED",
                "resolved": True,
                "commentTime": f"2026-06-01T{index // 60:02}:{index % 60:02}:00Z",
                "content": f"Historical resolved discussion {index}. " + "details " * 100,
            }
        )
    incremental = [
        {
            "commentBizId": "old-edited",
            "state": "OPENED",
            "resolved": False,
            "commentTime": "2026-04-01T10:00:00Z",
            "lastEditTime": CLOCK,
            "content": "Changed earlier evidence.",
            "children": [
                {
                    "commentBizId": "new-reply",
                    "commentTime": CLOCK,
                    "content": "New correction.",
                    "state": "OPENED",
                }
            ],
        }
    ]
    long_detail = fixture("mr_detail.json")
    long_detail["data"]["description"] = "Context. " * 350 + "Final acceptance evidence."
    deep_roots = [
        {
            "commentBizId": "deep-root",
            "state": "OPENED",
            "resolved": False,
            "children": [
                {
                    "commentBizId": "level-1",
                    "children": [
                        {
                            "commentBizId": "level-2",
                            "children": [
                                {
                                    "commentBizId": "level-3",
                                    "content": "Deep reply source evidence.",
                                }
                            ],
                        }
                    ],
                }
            ],
        }
    ]
    incremental.append(
        {
            "commentBizId": "old-resolved",
            "state": "OPENED",
            "resolved": True,
            "commentTime": "2026-04-01T00:00:00Z",
            "lastResolvedStatusChangeTime": CLOCK,
        }
    )
    ready_detail = fixture("mr_detail.json")
    ready_detail["data"].update(
        status="TO_BE_MERGED",
        allRequirementsPass=True,
        conflictCheckStatus="NO_CONFLICT",
    )
    native_response = {
        "patchSetBizId": "PS_SOURCE_8d91",
        "latest": True,
        "checkList": [
            {"taskName": "quality scan", "state": "FAIL", "required": True, "invalid": False}
        ],
        "commitStatuses": [],
    }
    return [
        Case(
            "metadata",
            [["mr", "view", *MR, "--show", "meta"]],
            ("fix: prevent duplicate order submission", "8d91c7b9"),
            api_budget=2,
        ),
        Case(
            "description",
            [["mr", "view", *MR, "--show", "description"]],
            ("Fix duplicate order submission.",),
            api_budget=1,
        ),
        Case(
            "long-description",
            [["mr", "view", *MR, "--show", "description"]],
            ("Final acceptance evidence.",),
            responses={"mr_detail.json": long_detail},
            api_budget=1,
        ),
        Case(
            "deep-discussion",
            [["mr", "comments", *MR, "--comment", "level-3"]],
            ("level-1", "level-2", "level-3", "Deep reply source evidence."),
            responses={"comments.json": _comments_for(deep_roots)},
            unique=("### deep-root",),
            api_budget=1,
        ),
        Case(
            "large-review",
            [["mr", "view", *MR]],
            (
                "open-old",
                "open-reply",
                "another-root",
                "Check idempotency invariant.",
                "Need a regression test.",
                "Review a different condition.",
                "resolved-74",
                "unit-test",
                "orders.py",
            ),
            legacy_commands=[
                ["mr", "view", *MR, "--show", "meta,timeline,checks"],
                ["mr", "comments", *MR, "--resolved", "false"],
            ],
            responses={"comments.json": _comments_for(roots)},
            api_budget=4,
        ),
        Case(
            "batch-discussions",
            [
                [
                    "mr",
                    "comments",
                    *MR,
                    "--comment",
                    "open-reply",
                    "--comment",
                    "another-root",
                    "--comment",
                    "open-old",
                ]
            ],
            ("Need a regression test.", "Review a different condition."),
            legacy_commands=[
                ["mr", "comments", *MR, "--comment", "open-reply"],
                ["mr", "comments", *MR, "--comment", "another-root"],
            ],
            responses={"comments.json": _comments_for(roots)},
            api_budget=1,
            unique=("### open-old", "### another-root"),
        ),
        Case(
            "threads-json",
            [["mr", "view", *MR, "--show", "threads", "--json"]],
            ('"complete":true', '"root_comment_biz_id":"open-old"', '"reply_count":1'),
            legacy_commands=[["mr", "comments", *MR, "--resolved", "false"]],
            responses={"comments.json": _comments_for(roots)},
            api_budget=2,
        ),
        Case(
            "snapshot",
            [["mr", "snapshot", *MR, "--json"]],
            ('"version":1', '"comment_biz_id":"CRMC_9f4a21"', "unit-test"),
            api_budget=5,
        ),
        Case(
            "incremental",
            [["mr", "view", *MR, "--show", "timeline", "--after", CLOCK]],
            (
                "comment:old-edited",
                "comment:new-reply",
                "comment:old-resolved",
                "activity_at:",
                "Changed earlier evidence.",
            ),
            legacy_commands=[["mr", "view", *MR, "--show", "timeline"]],
            responses={"comments.json": incremental},
            api_budget=3,
            event_pages=(
                (
                    "comment:old-resolved",
                    "comment:old-edited",
                    "comment:new-reply",
                    "commit_status:8d91c7b9e9c24d3f8a1f4c0a62d0f8fd8c0a51a2:unit-test",
                ),
            ),
        ),
        Case(
            "timeline-page",
            [
                [
                    "mr",
                    "view",
                    *MR,
                    "--show",
                    "timeline",
                    "--timeline-page",
                    str(page),
                    "--timeline-page-size",
                    "2",
                ]
                for page in range(1, 4)
            ],
            ("Page 1 (size 2), 5 selected events", "Page 2 (size 2)", "Page 3 (size 2)"),
            legacy_commands=[["mr", "view", *MR, "--show", "timeline"]],
            api_budget=9,
            event_pages=(
                ("patchset:PS_TARGET_7a10", "patchset:PS_SOURCE_8d91"),
                ("comment:CRMC_9f4a21", "comment:CRMC_a8317c"),
                ("commit_status:8d91c7b9e9c24d3f8a1f4c0a62d0f8fd8c0a51a2:unit-test",),
            ),
        ),
        Case(
            "native-gates",
            [["mr", "checks", *MR]],
            ("quality scan: [FAIL]", "status: blocked"),
            responses={"mr_detail.json": ready_detail, "checks.native": native_response},
            api_budget=4,
            host_budget=6,
        ),
        Case(
            "missing-comment",
            [["mr", "comments", *MR, "--comment", "missing-id"]],
            ("requested comment IDs not found",),
            responses={"comments.json": _comments_for(roots)},
            exit_codes=(1,),
            api_budget=1,
        ),
        Case(
            "malformed-threads",
            [["mr", "view", *MR, "--show", "threads", "--json"]],
            ("comment business ID is missing",),
            responses={"comments.json": [{"content": "missing business ID"}]},
            legacy_commands=[["mr", "comments", *MR]],
            exit_codes=(1,),
            api_budget=2,
        ),
    ]


def exact_evidence_gaps(case: Case, outputs: list[str], *, legacy: bool) -> list[str]:
    gaps = []
    if case.event_pages:
        actual = tuple(
            tuple(
                line.strip()[4:] for line in output.splitlines() if line.strip().startswith("id: ")
            )
            for output in outputs
        )
        if actual != case.event_pages:
            gaps.append("exact event identity and page boundaries")
    if case.name == "large-review":
        roots = (
            [
                line[4:]
                for output in outputs
                for line in output.splitlines()
                if line.startswith("### ")
            ]
            if legacy
            else [
                line[2:].split(" ", 1)[0]
                for line in outputs[0].splitlines()
                if line.startswith("- ") and " replies=" in line
            ]
        )
        if roots != ["open-old", "another-root"]:
            gaps.append("all unresolved root IDs exactly once")
    elif case.name == "threads-json":
        try:
            data = json.loads(outputs[0])
            threads = data["threads"]
            counts = data["counts"]
            valid = (
                data["complete"] is True
                and counts
                == {
                    "total_roots": 77,
                    "unresolved": 2,
                    "resolved": 75,
                    "unknown": 0,
                    "draft": 0,
                    "deleted": 0,
                }
                and [thread["root_comment_biz_id"] for thread in threads]
                == ["open-old", "another-root"]
                and threads[0]["reply_count"] == 1
                and threads[0]["patchset_biz_id"] == "PS_OLD"
                and threads[0]["file_path"] == "orders.py"
                and threads[0]["line_number"] == 12
                and threads[0]["outdated"] is True
                and threads[0]["latest"]["comment_biz_id"] == "open-reply"
                and threads[1]["reply_count"] == 0
            )
        except (ValueError, KeyError, TypeError, IndexError):
            valid = False
        if not valid:
            gaps.append("complete thread JSON with counts, root IDs and old patchset location")
    elif case.name in {"missing-comment", "malformed-threads"} and any(outputs):
        gaps.append("no partial successful stdout on invalid comments")
    return gaps


def run_case(case: Case, *, legacy: bool, tokenizer=None) -> dict[str, Any]:
    commands = case.legacy_commands if legacy and case.legacy_commands else case.commands
    replay = Replay(responses=case.responses)
    transcript: list[str] = []
    responses: list[str] = []
    stdout_outputs: list[str] = []
    stdout_bytes = 0
    stderr_bytes = 0
    command_bytes = 0
    exits = []
    for command in commands:
        result = replay.invoke(command)
        line = shlex.join(["yx-llm", *command])
        command_bytes += len(line.encode())
        stdout_bytes += len(result.stdout.encode())
        stderr_bytes += len(result.stderr.encode())
        transcript.extend([line, result.stdout, result.stderr])
        responses.extend([result.stdout, result.stderr])
        stdout_outputs.append(result.stdout)
        exits.append(result.exit_code)
    evidence = "\n".join(responses)
    missing = [value for value in case.required if value not in evidence]
    missing.extend(exact_evidence_gaps(case, stdout_outputs, legacy=legacy))
    duplicates = [value for value in case.unique if evidence.count(value) != 1]
    if case.name == "snapshot" and transcript[1] != (FIXTURES / "snapshot_v1.json").read_text():
        missing.append("version 1 snapshot baseline bytes")
    raw_requests = sum(call[:2] == ["yunxiao", "api"] for call in replay.calls)
    native_requests = any(
        call[:2] == ["yunxiao", "mr"] and "--help" not in call for call in replay.calls
    )
    complete = (
        not missing
        and not duplicates
        and exits
        == list(case.exit_codes if len(commands) == len(case.exit_codes) else (0,) * len(commands))
    )
    host_budget = case.host_budget if case.host_budget is not None else case.api_budget
    budget_ok = legacy or (
        (case.api_budget is None or raw_requests <= case.api_budget)
        and (host_budget is None or len(replay.calls) <= host_budget)
    )
    return {
        "name": case.name,
        "complete": complete,
        "budget_ok": budget_ok,
        "missing": missing,
        "unexpected_counts": duplicates,
        "exit_codes": exits,
        "cli_calls": len(commands),
        "host_calls": len(replay.calls),
        "known_api_calls": raw_requests,
        "api_calls": None if native_requests else raw_requests,
        "api_budget": case.api_budget,
        "host_budget": host_budget,
        "command_bytes": command_bytes,
        "stdout_bytes": stdout_bytes,
        "stderr_bytes": stderr_bytes,
        "bytes": command_bytes + stdout_bytes + stderr_bytes,
        "tokens": sum(len(tokenizer.encode_ordinary(text)) for text in transcript)
        if tokenizer
        else None,
    }


def _legacy_cli() -> bool:
    from typer.testing import CliRunner

    from yx_llm.cli import app

    result = CliRunner().invoke(app, ["mr", "view", "--help"], color=False)
    return "--include-resolved" not in result.stdout


def get_tokenizer(enabled: bool):
    if not enabled:
        return None
    try:
        tiktoken = importlib.import_module("tiktoken")
    except ImportError as exc:
        raise SystemExit(
            "Install the optional tokenizer with uv run --with tiktoken python -m evals --tokens"
        ) from exc
    return tiktoken.get_encoding("o200k_base")


def run_baseline(ref: str, *, selection: str | None, tokens: bool) -> dict:
    commit = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"],
        cwd=ROOT,
        text=True,
    ).strip()
    archive = subprocess.check_output(["git", "archive", commit, "src/yx_llm"], cwd=ROOT)
    with tempfile.TemporaryDirectory(prefix="yx-llm-eval-") as directory:
        with tarfile.open(fileobj=io.BytesIO(archive)) as source:
            source.extractall(directory, filter="data")
        env = dict(os.environ)
        env["PYTHONPATH"] = os.pathsep.join([str(Path(directory) / "src"), str(ROOT)])
        command = [sys.executable, "-m", "evals", "--json", "--worker"]
        if selection:
            command.extend(["--case", selection])
        if tokens:
            command.append("--tokens")
        raw = subprocess.check_output(command, cwd=ROOT, env=env)
        return {"revision": commit, **json.loads(raw)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--baseline")
    parser.add_argument("--case")
    parser.add_argument("--tokens", action="store_true")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    tokenizer = get_tokenizer(args.tokens)
    selected = [case for case in cases() if not args.case or case.name == args.case]
    if not selected:
        parser.error("unknown evaluation case")
    legacy = _legacy_cli()
    results = [run_case(case, legacy=legacy, tokenizer=tokenizer) for case in selected]
    output: dict[str, Any] = {"tokenizer": "o200k_base" if tokenizer else None, "cases": results}
    if args.baseline:
        baseline = run_baseline(args.baseline, selection=args.case, tokens=args.tokens)
        output["baseline"] = baseline
        old = {item["name"]: item for item in baseline["cases"]}
        complete_pairs = [
            (old[item["name"]], item)
            for item in results
            if item["complete"] and old[item["name"]]["complete"]
        ]
        output["comparable"] = {
            "cases": len(complete_pairs),
            **{
                name: {
                    "baseline": sum(pair[0][name] for pair in complete_pairs),
                    "current": sum(pair[1][name] for pair in complete_pairs),
                }
                for name in (
                    "host_calls",
                    "cli_calls",
                    "known_api_calls",
                    "bytes",
                    *(("tokens",) if tokenizer else ()),
                )
            },
        }
        output["repaired"] = [
            item["name"]
            for item in results
            if item["complete"] and not old[item["name"]]["complete"]
        ]
    if args.json:
        print(json.dumps(output, ensure_ascii=False))
    else:
        for row in results:
            print(
                f"{row['name']}: {'PASS' if row['complete'] and row['budget_ok'] else 'FAIL'} "
                f"CLI={row['cli_calls']} host={row['host_calls']} "
                f"API={row['api_calls'] if row['api_calls'] is not None else 'unknown'} "
                f"(known={row['known_api_calls']}) "
                f"bytes={row['bytes']}",
                end="",
            )
            if row["tokens"] is not None:
                print(f" tokens={row['tokens']}", end="")
            print()
            if row["missing"] or row["unexpected_counts"]:
                print("  missing:", row["missing"], "counts:", row["unexpected_counts"])
            if not row["budget_ok"]:
                print(f"  exceeded budget: host={row['host_budget']} API={row['api_budget']}")
        if "comparable" in output:
            print("Comparable complete tasks:", json.dumps(output["comparable"]))
            print("Repaired tasks:", ", ".join(output["repaired"]) or "(none)")
    return int(args.strict and not all(row["complete"] and row["budget_ok"] for row in results))


if __name__ == "__main__":
    raise SystemExit(main())
