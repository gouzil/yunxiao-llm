from __future__ import annotations

import pytest

from yx_llm.errors import YxLlmError
from yx_llm.selectors import parse_repo_selector, resolve_mr_ref


def test_parse_organization_project_repo_path() -> None:
    parsed = parse_repo_selector("company/platform/order-service")

    assert parsed.organization_id == "company"
    assert parsed.repo.display == "company/platform/order-service"
    assert parsed.repo.repository_id == "platform%2Forder-service"
    assert parsed.repo.source == "path"


def test_parse_organization_repository_id() -> None:
    parsed = parse_repo_selector("org-1/2813489")

    assert parsed.organization_id == "org-1"
    assert parsed.repo.display == "org-1/2813489"
    assert parsed.repo.repository_id == "2813489"
    assert parsed.repo.source == "path"


def test_parse_bare_repository_id_is_rejected() -> None:
    with pytest.raises(YxLlmError) as exc:
        parse_repo_selector("2813489")

    assert exc.value.category == "selector"
    assert "<organization>/<repository-id-or-full-path>" in exc.value.message


@pytest.mark.parametrize(
    "selector",
    ["org-1/", "/repository", "//", "org-1//repo", "org-1/repo//sub"],
)
def test_parse_repository_address_requires_both_parts(selector: str) -> None:
    with pytest.raises(YxLlmError) as exc:
        parse_repo_selector(selector)

    assert exc.value.category == "selector"


@pytest.mark.parametrize("marker", ["merge_request", "change"])
def test_parse_codeup_mr_url(marker: str) -> None:
    parsed = parse_repo_selector(
        f"https://codeup.example.com/company/platform/order-service/{marker}/128"
    )

    assert parsed.organization_id == "company"
    assert parsed.repo.display == "company/platform/order-service"
    assert parsed.repo.repository_id == "platform%2Forder-service"
    assert parsed.local_id == 128


def test_parse_codeup_repo_url_preserves_change_path_segment() -> None:
    parsed = parse_repo_selector("https://codeup.example.com/company/platform/change")

    assert parsed.repo.display == "company/platform/change"
    assert parsed.local_id is None


def test_resolve_local_id_requires_explicit_repo() -> None:
    with pytest.raises(YxLlmError) as exc:
        resolve_mr_ref("128", repo=None, command="yx-llm mr view")

    assert exc.value.category == "selector"
    assert exc.value.next_commands == [
        "yx-llm mr view 128 --repo <organization>/<repository-id-or-full-path>"
    ]


def test_resolve_local_id_preserves_full_repository_address() -> None:
    ref = resolve_mr_ref(
        "128",
        repo="company/platform/order-service",
        command="yx-llm mr view",
    )

    assert ref.organization_id == "company"
    assert ref.repo.display == "company/platform/order-service"
    assert ref.repo.repository_id == "platform%2Forder-service"
    assert "endpoint" not in ref.model_dump()


def test_resolve_codeup_mr_url_preserves_full_repository_address() -> None:
    ref = resolve_mr_ref(
        "https://codeup.example.com/company/platform/order-service/merge_request/128",
        repo=None,
        command="yx-llm mr view",
    )

    assert ref.organization_id == "company"
    assert ref.repo.display == "company/platform/order-service"
    assert ref.local_id == 128
