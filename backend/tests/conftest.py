import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.dataset import load_dataset
from backend.app.main import create_app
from backend.app.settings import Settings


@pytest.fixture(scope="session")
def real_dataset():
    return load_dataset(Settings().dataset)


@pytest.fixture(scope="session")
def client():
    with TestClient(create_app(Settings())) as api:
        yield api


@pytest.fixture
def custom_client(tmp_path):
    def create(source: str):
        path = tmp_path / "custom.json"
        path.write_text(source, encoding="utf-8")
        return TestClient(create_app(Settings(dataset=path)))

    return create


@pytest.fixture
def make_dataset(tmp_path: Path):
    def load(*rows):
        source = tmp_path / "usage.json"
        source.write_text(json.dumps(rows), encoding="utf-8")
        return load_dataset(source)

    return load


@pytest.fixture
def row():
    return {
        "date": "2026-10-01",
        "service": "sample-api",
        "region": "sample-region",
        "requests": 100,
        "errors": 2,
        "p95_ms": 120,
        "cost_usd": 0.1,
    }
