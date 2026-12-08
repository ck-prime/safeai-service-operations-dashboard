from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.settings import Settings


def test_production_requires_complete_build(tmp_path):
    (tmp_path / "index.html").write_text("dashboard")
    with pytest.raises(RuntimeError, match="Production frontend build is missing"):
        create_app(replace(Settings(), frontend_dist=tmp_path))


def test_frontend_mount_preserves_api_and_http_semantics(tmp_path):
    (tmp_path / "index.html").write_text("<html>dashboard</html>")
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "app-abcdefgh.js").write_text("export {}")
    (assets / "app-abcdefgh.css").write_text("body {}")
    (tmp_path / "private.txt").write_text("outside the static mount")
    with TestClient(create_app(replace(Settings(), frontend_dist=tmp_path))) as client:
        root = client.get("/")
        assert root.status_code == 200
        assert root.headers["content-type"].startswith("text/html")
        assert root.headers["cache-control"] == "no-store"
        assert root.headers["x-content-type-options"] == "nosniff"
        assert client.head("/").content == b""
        assert client.post("/").status_code == 405
        assert "HEAD" in client.post("/").headers["allow"]

        asset = client.get("/assets/app-abcdefgh.js")
        assert asset.text == "export {}"
        assert asset.headers["cache-control"] == "public, max-age=31536000, immutable"
        assert (
            client.get(
                "/assets/app-abcdefgh.js", headers={"If-None-Match": asset.headers["etag"]}
            ).status_code
            == 304
        )
        assert client.post("/assets/app-abcdefgh.js").status_code == 405

        for path in (
            "/api/v1/unknown",
            "/assets/missing.js",
            "/assets/missing.css",
            "/assets/missing.png",
            "/assets/%2e%2e/private.txt",
        ):
            response = client.get(path)
            assert response.status_code == 404
            assert response.json()["error"]["code"] == "http_error"

        for path in ("/docs", "/redoc", "/openapi.json", "/api/v1/health", "/api/v1/overview"):
            assert client.get(path).status_code == 200


def test_static_mount_rejects_symlink_outside_asset_directory(tmp_path):
    (tmp_path / "index.html").write_text("dashboard")
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "app.js").write_text("export {}")
    (assets / "app.css").write_text("body {}")
    private = tmp_path / "private.txt"
    private.write_text("outside the static mount")
    try:
        (assets / "outside.txt").symlink_to(private)
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        pytest.skip("Creating symlinks requires privileges on this Windows installation")
    with TestClient(create_app(replace(Settings(), frontend_dist=tmp_path))) as client:
        assert client.get("/assets/outside.txt").status_code == 404


def test_environment_only_enables_frontend_in_production(monkeypatch, tmp_path):
    monkeypatch.setenv("FRONTEND_DIST", str(tmp_path))
    monkeypatch.setenv("APP_ENV", "development")
    assert Settings.from_env().frontend_dist is None
    monkeypatch.setenv("APP_ENV", "production")
    assert Settings.from_env().frontend_dist == tmp_path
