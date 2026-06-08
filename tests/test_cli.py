from __future__ import annotations

from typer.testing import CliRunner

from yx_llm import cli
from yx_llm.config import load_settings, require_config
from yx_llm.models import (
    MrComment,
    MrCommentOutput,
    MrReviewOutput,
    NormalizedRepo,
    NormalizedMrRef,
)


runner = CliRunner()


def test_doctor_missing_config_outputs_error(monkeypatch) -> None:
    monkeypatch.setattr(cli, "load_settings", lambda: load_settings(env={}))

    result = runner.invoke(cli.app, ["doctor"])

    assert result.exit_code == 1
    assert "Missing" not in result.output
    assert "YUNXIAO_TOKEN" in result.output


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
            endpoint="https://devops.example.com",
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

