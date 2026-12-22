"""Exercise the extension through locally compiled yunxiao binaries and a loopback Codeup API."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Any
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
BASE = "/oapi/v1/codeup/organizations/platform/repositories"
MR_PATH = f"{BASE}/42/changeRequests/128"
HEAD = "8d91c7b9e9c24d3f8a1f4c0a62d0f8fd8c0a51a2"
PATCHSET = "PS_SOURCE_8d91"
COMMENT = "CRMC_9f4a21"
REPLY = "CRMC_a8317c"
TOKEN = "synthetic-loopback-credential"


def fixture(name: str):
    return json.loads((FIXTURES / name).read_text())


class Codeup:
    def __init__(self):
        self.comments = fixture("comments.json")["data"]["comments"]
        self.detail = fixture("mr_detail.json")["data"]
        self.detail.update(
            status="TO_BE_MERGED", allRequirementsPass=True, conflictCheckStatus="NO_CONFLICT"
        )
        self.requests: list[tuple[str, str, dict | None]] = []
        self.errors: list[str] = []

    def handler(self):
        state = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                pass

            def do_GET(self):
                self.handle_request()

            def do_POST(self):
                self.handle_request()

            def do_PUT(self):
                self.handle_request()

            def handle_request(self):
                path = urlsplit(self.path).path
                query = parse_qs(urlsplit(self.path).query)
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length)) if length else None
                state.requests.append((self.command, path, body))
                try:
                    assert self.headers.get("x-yunxiao-token") == TOKEN, (
                        "unexpected test credential"
                    )
                    repo = {
                        "id": 42,
                        "pathWithNamespace": "platform/service",
                        "webUrl": "https://example.test/platform/service",
                    }
                    if path == BASE:
                        result = [repo]
                    elif path == BASE + "/42":
                        result = repo
                    elif path == MR_PATH:
                        result = state.detail
                    elif path == MR_PATH + "/diffs/patches":
                        items = fixture("patchsets.json")["data"]["items"]
                        result = list(reversed(items))
                    elif path == MR_PATH + "/comments/list":
                        assert self.command == "POST"
                        assert isinstance(body, dict)
                        result = state.comments
                    elif path.endswith("/commits/" + HEAD + "/statuses"):
                        result = fixture("statuses.json")["data"]["statuses"]
                    elif path.endswith("/pipelines/42/runs/10086"):
                        result = fixture("flow_run.json")
                    elif path == MR_PATH + "/ciCheckList":
                        assert query.get("patchSetBizId") == [PATCHSET], query
                        result = {
                            "latest": True,
                            "status": "PASS",
                            "check_list": [
                                {
                                    "task_name": "scan",
                                    "state": "PASS",
                                    "required": True,
                                    "invalid": False,
                                }
                            ],
                            "commit_statuses": [
                                {
                                    "sha": HEAD,
                                    "context": "unit-test",
                                    "required": False,
                                    "state": "success",
                                }
                            ],
                            "check_stat_info": {"success_count": 2},
                            "item_count": 2,
                        }
                    elif path == MR_PATH + "/comments/" + COMMENT:
                        assert self.command == "PUT"
                        assert isinstance(body, dict)
                        assert set(body) in ({"content"}, {"content", "resolved"}), body
                        if "resolved" in body:
                            assert body["content"] == state.comments[0]["content"], body
                        state.comments[0].update(body)
                        result = {"result": True}
                    elif path == MR_PATH + "/diffs/changeTree":
                        result = fixture("change_tree.json")
                    else:
                        raise AssertionError(f"unexpected route {self.command} {path}")
                except AssertionError as exc:
                    state.errors.append(str(exc))
                    self.send_error(400, str(exc))
                    return
                encoded = json.dumps(result).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(encoded)))
                self.end_headers()
                self.wfile.write(encoded)

        return Handler


def check_host(host: Path, endpoint: str, state: Codeup, *, current: bool):
    with tempfile.TemporaryDirectory(prefix="yx-mr-loopback-") as temporary:
        home = Path(temporary)
        credentials = home / ".config" / "yunxiao" / "credentials.json"
        credentials.parent.mkdir(parents=True)
        credentials.write_text(
            json.dumps(
                {
                    "version": 1,
                    "credentials": [
                        {
                            "endpoint": endpoint,
                            "token": TOKEN,
                            "active": True,
                            "user": {"id": "test-user"},
                        }
                    ],
                }
            )
        )
        credentials.chmod(0o600)
        # Scope the home directory and every Yunxiao setting to this child process.
        env = {k: v for k, v in os.environ.items() if not k.startswith("YUNXIAO_")}
        env.update(
            {
                "HOME": str(home),
                "YUNXIAO_CONFIG_DIR": str(home / "extensions-config"),
                "YUNXIAO_ENDPOINT": endpoint,
                "PATH": str(host.parent) + os.pathsep + env["PATH"],
                "UV_NO_SYNC": "1",
                "YUNXIAO_NO_EXTENSION_UPDATE_NOTIFIER": "1",
            }
        )

        def run(args: list[str], *, text: str | None = None, expect: int = 0) -> str:
            process = subprocess.run(
                [str(host), *args],
                cwd=home,
                env=env,
                input=text,
                text=True,
                capture_output=True,
                timeout=40,
                check=False,
            )
            if process.returncode != expect:
                raise RuntimeError(
                    f"{args}: exit={process.returncode}\n{process.stdout}\n{process.stderr}"
                )
            return process.stdout

        run(["extension", "install", str(ROOT), "--yes"])
        doctor = run(["llm", "doctor"])
        availability = "ok" if current else "optional unavailable"
        assert f"P1 comment update: {availability}" in doctor, doctor
        assert f"P1 native checks: {availability}" in doctor, doctor
        base = ["llm", "mr"]
        target = ["128", "--repo", "platform/42"]
        start = len(state.requests)
        overview = run([*base, "view", *target])
        assert COMMENT in overview
        assert HEAD in overview
        assert len(state.requests) - start == 4, state.requests[start:]
        payload = json.loads(run([*base, "view", *target, "--show", "threads", "--json"]))
        assert payload["complete"]
        assert payload["counts"]["unresolved"] == 1
        assert payload["threads"][0]["reply_count"] == 1
        tree = run([*base, "comments", *target, "--comment", REPLY, "--comment", COMMENT])
        assert tree.count(f"### {COMMENT}") == 1
        assert json.loads(run([*base, "snapshot", *target, "--json"]))["version"] == 1
        checks = run([*base, "checks", *target])
        if not current:
            assert "unsupported_host" in checks, checks
            assert "unit-test" in checks, checks
            before = len(state.requests)
            run([*base, "comment-edit", *target, "--comment", COMMENT, "--body", "new"], expect=1)
            run([*base, "resolve-comment", *target, "--comment", COMMENT], expect=1)
            assert len(state.requests) == before, state.requests[before:]
            print(
                "legacy host: overview, thread index, batch reads, snapshot, checks fallback, "
                "unsupported writes and capability probe passed"
            )
            return

        assert "status: ready" in checks, checks
        assert "scan: [PASS]" in checks, checks
        native = json.loads(
            run(
                [
                    "mr",
                    "checks",
                    "128",
                    "--organization",
                    "platform",
                    "--repo",
                    "42",
                    "--json",
                    "patchSetBizId,latest,checkList,commitStatuses",
                ]
            )
        )
        assert native["patchSetBizId"] == PATCHSET
        assert native["latest"]
        text = " first line\r\n\r\n最后一行\n"
        write_start = len(state.requests)
        edited = run(
            [*base, "comment-edit", *target, "--comment", COMMENT, "--body-file", "-"], text=text
        )
        assert "verified: true" in edited
        assert state.comments[0]["content"] == text
        resolved = run([*base, "resolve-comment", *target, "--comment", COMMENT])
        assert "verified: true" in resolved
        assert state.comments[0]["resolved"] is True
        reopened = run([*base, "unresolve-comment", *target, "--comment", COMMENT])
        assert "verified: true" in reopened
        assert state.comments[0]["resolved"] is False
        writes = [body for method, _, body in state.requests[write_start:] if method == "PUT"]
        assert writes == [
            {"content": text},
            {"content": text, "resolved": True},
            {"content": text, "resolved": False},
        ], writes
        before = len(state.requests)
        run([*base, "resolve-comment", *target, "--comment", REPLY], expect=1)
        assert not any(method == "PUT" for method, _, _ in state.requests[before:])
        assert not state.errors, state.errors
        print(
            "current host: native CI query, exact edit, resolve/unresolve, "
            "read-back and root guard passed"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, type=Path)
    parser.add_argument("--legacy-host", type=Path)
    args = parser.parse_args()
    state = Codeup()
    server = ThreadingHTTPServer(("127.0.0.1", 0), state.handler())
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        endpoint = f"http://127.0.0.1:{server.server_port}"
        if args.legacy_host is not None:
            check_host(args.legacy_host.resolve(), endpoint, state, current=False)
        check_host(args.host.resolve(), endpoint, state, current=True)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    main()
