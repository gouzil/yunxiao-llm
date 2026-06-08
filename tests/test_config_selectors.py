from __future__ import annotations

import pytest

from yx_llm.config import load_settings, require_config
from yx_llm.errors import MissingConfigError, YxLlmError
from yx_llm.selectors import parse_repo_selector, resolve_mr_ref


def test_config_uses_only_yunxiao_token_for_secret() -> None:
    settings = load_settings(
        env={
            "YUNXIAO_TOKEN": "secret-token",
            "YUNXIAO_ORG_ID": "org-1",
            "YUNXIAO_ENDPOINT": "https://devops.example.com/",
            "YUNXIAO_DEFAULT_REPO": "platform/order-service",
        }
    )
    config = require_config(settings, command="yx-llm doctor")

    assert config.token == "secret-token"
    assert config.endpoint == "https://devops.example.com"
    assert config.default_repo == "platform/order-service"


def test_missing_config_reports_keys() -> None:
    settings = load_settings(env={})

    with pytest.raises(MissingConfigError) as exc:
        require_config(settings, command="yx-llm doctor")

    assert exc.value.missing == ["YUNXIAO_TOKEN", "YUNXIAO_ORG_ID", "YUNXIAO_ENDPOINT"]


def test_parse_project_repo_path() -> None:
    parsed = parse_repo_selector("company/platform/order-service")

    assert parsed.repo.display == "company/platform/order-service"
    assert parsed.repo.repository_id == "company%2Fplatform%2Forder-service"
    assert parsed.repo.source == "path"


def test_parse_repository_id() -> None:
    parsed = parse_repo_selector("2813489")

    assert parsed.repo.display == "2813489"
    assert parsed.repo.repository_id == "2813489"
    assert parsed.repo.source == "id"


def test_parse_codeup_mr_url() -> None:
    parsed = parse_repo_selector(
        "https://codeup.example.com/company/platform/order-service/merge_request/128"
    )

    assert parsed.repo.display == "company/platform/order-service"
    assert parsed.repo.repository_id == "company%2Fplatform%2Forder-service"
    assert parsed.local_id == 128


def test_resolve_local_id_requires_repo(sample_config) -> None:
    with pytest.raises(YxLlmError) as exc:
        resolve_mr_ref("128", repo=None, config=sample_config, command="yx-llm mr view")

    assert exc.value.category == "selector"


@pytest.fixture
def sample_config():
    settings = load_settings(
        env={
            "YUNXIAO_TOKEN": "secret-token",
            "YUNXIAO_ORG_ID": "org-1",
            "YUNXIAO_ENDPOINT": "https://devops.example.com",
        }
    )
    return require_config(settings, command="test")
