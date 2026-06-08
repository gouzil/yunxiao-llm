from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture
def fixture_json():
    def load(name: str):
        path = Path(__file__).parent / "fixtures" / name
        return json.loads(path.read_text())

    return load

