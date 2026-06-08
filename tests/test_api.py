from __future__ import annotations

import json

import httpx
import pytest

from yx_llm.api import YunxiaoApiClient
from yx_llm.config import load_settings, require_config
from yx_llm.errors import YxLlmError
from yx_llm.models import GetChangeRequestTreeRequest, ListMergeRequestCommentsRequest, dump_request


def test_api_client_serializes_aliases_and_auth_header() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.raw_path.decode()
        seen["headers"] = request.headers
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"data": {"ok": True}})

    client = YunxiaoApiClient(
        _config(), client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    result = client.list_merge_request_comments(
        ListMergeRequestCommentsRequest(
            repository_id="platform%2Forder-service",
            local_id=128,
            comment_biz_id_list=["CRMC_1"],
            comment_type="GLOBAL_COMMENT",
        )
    )

    assert result == {"ok": True}
    assert seen["path"] == (
        "/oapi/v1/codeup/organizations/org-1/repositories/"
        "platform%2Forder-service/changeRequests/128/comments/list"
    )
    assert seen["headers"]["x-yunxiao-token"] == "secret-token"
    assert seen["body"] == {
        "commentBizIdList": ["CRMC_1"],
        "commentType": "GLOBAL_COMMENT",
    }


def test_api_client_classifies_permission_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"message": "forbidden"})

    client = YunxiaoApiClient(
        _config(), client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    with pytest.raises(YxLlmError) as exc:
        client.list_merge_request_comments(
            ListMergeRequestCommentsRequest(repository_id="r", local_id=1)
        )

    assert exc.value.category == "permission"


def test_api_client_rejects_redirects() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "https://account-devops.example.com/login"})

    client = YunxiaoApiClient(
        _config(), client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    with pytest.raises(YxLlmError) as exc:
        client.list_merge_request_comments(
            ListMergeRequestCommentsRequest(repository_id="r", local_id=1)
        )

    assert exc.value.category == "api"
    assert "HTTP 302" in exc.value.message
    assert "account-devops.example.com" in exc.value.message


def test_change_tree_request_uses_patch_set_query_names() -> None:
    req = GetChangeRequestTreeRequest(
        repository_id="r",
        local_id=1,
        from_patchset_id="PS_TARGET",
        to_patchset_id="PS_SOURCE",
    )

    assert dump_request(req, exclude={"repository_id", "local_id"}) == {
        "fromPatchSetId": "PS_TARGET",
        "toPatchSetId": "PS_SOURCE",
    }


def _config():
    return require_config(
        load_settings(
            env={
                "YUNXIAO_TOKEN": "secret-token",
                "YUNXIAO_ORG_ID": "org-1",
                "YUNXIAO_ENDPOINT": "https://devops.example.com",
            }
        ),
        command="test",
    )
