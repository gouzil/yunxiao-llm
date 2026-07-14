from __future__ import annotations

import subprocess

from typer.testing import CliRunner

from yx_llm import cli, config
from yx_llm.models import (
    MrComment,
    MrCommentOutput,
    MrReviewOutput,
    NormalizedMrRef,
    NormalizedRepo,
)

runner = CliRunner()


def test_doctor_missing_yunxiao_cli_outputs_install_hint(monkeypatch) -> None:
    def missing(argv, **kwargs):
        raise FileNotFoundError

    monkeypatch.setattr(config.subprocess, "run", missing)

    result = runner.invoke(cli.app, ["doctor"])

    assert result.exit_code == 1
    assert "gouzil/yunxiao-cli" in result.output
    assert "yunxiao CLI: failed" in result.output
    assert "status: unhealthy" in result.output
    assert "YUNXIAO_TOKEN" not in result.output


def test_build_service_does_not_preload_auth_or_config(monkeypatch) -> None:
    def unexpected(argv, **kwargs):
        raise AssertionError(f"unexpected yunxiao call: {argv}")

    monkeypatch.setattr(config.subprocess, "run", unexpected)

    service = cli.build_service("yx-llm mr view")

    assert service is not None


def test_doctor_checks_login_without_default_context(monkeypatch) -> None:
    calls: list[list[str]] = []

    def run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, '{"active":true}', "")

    monkeypatch.setattr(config.subprocess, "run", run)

    result = runner.invoke(cli.app, ["doctor"])

    assert result.exit_code == 0
    assert calls == [["yunxiao", "auth", "status", "--json", "active"]]
    assert "active login: ok" in result.output
    assert "endpoint" not in result.output
    assert "organization_id" not in result.output
    assert "default_repo" not in result.output


def test_doctor_probes_explicit_repository_and_mr(monkeypatch) -> None:
    calls: list[list[str]] = []

    def run(argv, **kwargs):
        calls.append(argv)
        if argv[1:3] == ["auth", "status"]:
            output = '{"active":true}'
        elif argv[3].endswith("?search=platform%2Forder-service&perPage=100"):
            output = '[{"id":7123450,"pathWithNamespace":"org-1/platform/order-service"}]'
        else:
            output = "{}"
        return subprocess.CompletedProcess(argv, 0, output, "")

    monkeypatch.setattr(config.subprocess, "run", run)

    result = runner.invoke(
        cli.app,
        ["doctor", "--repo", "org-1/platform/order-service", "--mr", "128"],
    )

    assert result.exit_code == 0
    assert calls[1][3] == (
        "/oapi/v1/codeup/organizations/org-1/repositories?"
        "search=platform%2Forder-service&perPage=100"
    )
    assert calls[2][3] == (
        "/oapi/v1/codeup/organizations/org-1/repositories/7123450/changeRequests/128"
    )
    assert "merge request (`128`): ok" in result.output


def test_comment_command_success(monkeypatch) -> None:
    fake = FakeService()
    monkeypatch.setattr(cli, "build_service", lambda command: fake)

    result = runner.invoke(
        cli.app,
        ["mr", "comment", "128", "--repo", "platform/order-service", "--body", "looks good"],
    )

    assert result.exit_code == 0
    assert "action: create_global_comment" in result.output
    assert "comment: CRMC_new" in result.output
    assert fake.closed


def test_comment_empty_body_fails_before_write(monkeypatch) -> None:
    fake = FakeService()
    monkeypatch.setattr(cli, "build_service", lambda command: fake)

    result = runner.invoke(
        cli.app,
        ["mr", "comment", "128", "--repo", "platform/order-service", "--body", "   "],
    )

    assert result.exit_code == 1
    assert "body cannot be empty" in result.output
    assert not fake.wrote


def test_review_command_success(monkeypatch) -> None:
    fake = FakeService()
    monkeypatch.setattr(cli, "build_service", lambda command: fake)

    result = runner.invoke(
        cli.app,
        [
            "mr",
            "review",
            "128",
            "--repo",
            "platform/order-service",
            "--opinion",
            "PASS",
            "--body",
            "approved",
        ],
    )

    assert result.exit_code == 0
    assert "review_opinion: PASS" in result.output


class FakeService:
    def __init__(self) -> None:
        self.closed = False
        self.wrote = False
        self.ref = NormalizedMrRef(
            local_id=128,
            repo=NormalizedRepo(
                repository_id="platform%2Forder-service",
                display="platform/order-service",
                source="path",
            ),
            organization_id="org-1",
        )

    def close(self) -> None:
        self.closed = True

    def comment(self, *args, **kwargs):
        self.wrote = True
        return MrCommentOutput(
            ref=self.ref,
            action="create_global_comment",
            comment=MrComment(
                comment_biz_id="CRMC_new",
                comment_type="GLOBAL_COMMENT",
                content="looks good",
                state="OPENED",
                resolved=False,
            ),
        )

    def review(self, *args, **kwargs):
        self.wrote = True
        return MrReviewOutput(ref=self.ref, review_opinion=kwargs["opinion"], result=True)
