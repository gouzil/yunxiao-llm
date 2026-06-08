from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from pathlib import Path

from .errors import MissingConfigError
from .models import YunxiaoConfig, YunxiaoSettings


def load_local_config(path: Path | None = None) -> dict[str, str]:
    candidates = (
        [path]
        if path
        else [Path.cwd() / ".yx-llm.toml", Path.home() / ".config/yx-llm/config.toml"]
    )
    for candidate in candidates:
        if candidate and candidate.exists():
            with candidate.open("rb") as fh:
                data = tomllib.load(fh)
            section = data.get("yunxiao", data)
            return {str(key): str(value) for key, value in section.items() if value is not None}
    return {}


def load_settings(
    *,
    env: Mapping[str, str] | None = None,
    config_path: Path | None = None,
) -> YunxiaoSettings:
    source = env or os.environ
    local = load_local_config(config_path)
    endpoint = source.get("YUNXIAO_ENDPOINT") or local.get("endpoint")
    organization_id = (
        source.get("YUNXIAO_ORG_ID") or local.get("organization_id") or local.get("org_id")
    )
    default_repo = source.get("YUNXIAO_DEFAULT_REPO") or local.get("default_repo")
    token = source.get("YUNXIAO_TOKEN")
    return YunxiaoSettings(
        endpoint=endpoint.rstrip("/") if endpoint else None,
        organization_id=organization_id,
        token=token,
        default_repo=default_repo,
    )


def require_config(settings: YunxiaoSettings, *, command: str) -> YunxiaoConfig:
    missing: list[str] = []
    if not settings.token:
        missing.append("YUNXIAO_TOKEN")
    if not settings.organization_id:
        missing.append("YUNXIAO_ORG_ID")
    if not settings.endpoint:
        missing.append("YUNXIAO_ENDPOINT")
    if missing:
        raise MissingConfigError(missing, command=command)
    return YunxiaoConfig(
        endpoint=settings.endpoint or "",
        organization_id=settings.organization_id or "",
        token=settings.token or "",
        default_repo=settings.default_repo,
    )


def auth_headers(config: YunxiaoConfig) -> dict[str, str]:
    return {"x-yunxiao-token": config.token}


def redact_secret(value: str | None) -> str:
    if not value:
        return "(not set)"
    if len(value) <= 8:
        return "<redacted>"
    return f"{value[:4]}...{value[-4:]}"
