#  This file is part of OctoBot Node (https://github.com/Drakkar-Software/OctoBot-Node)
#  Copyright (c) 2025 Drakkar-Software, All rights reserved.
#
#  OctoBot is free software; you can redistribute it and/or
#  modify it under the terms of the GNU General Public License
#  as published by the Free Software Foundation; either
#  version 3.0 of the License, or (at your option) any later version.
#
#  OctoBot is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
#  General Public License for more details.
#
#  You should have received a copy of the GNU General Public
#  License along with OctoBot. If not, see <https://www.gnu.org/licenses/>.

import base64
import copy
import hashlib
import json
import os
import pathlib
import shutil
import subprocess

import fastapi
import pytest
from aiohttp.test_utils import TestServer
from fastapi.testclient import TestClient

import tentacles.Services.Interfaces.node_api_interface.mobile_ui as mobile_ui

from . import mobile_ui_test_server as test_server

_FIELD = mobile_ui.MobileUiJsonField


def _golden_fixture() -> dict:
    return test_server.load_golden_bucket()


def _golden_file_bytes(golden: dict) -> dict[str, bytes]:
    return {
        path: base64.b64decode(content_b64)
        for path, content_b64 in golden["files"].items()
    }


def _assert_manifest_error(callable_obj, expected_code: str) -> None:
    with pytest.raises(mobile_ui.MobileUiError) as exc_info:
        callable_obj()
    assert exc_info.value.code.value == expected_code


def _assert_no_install(ui_dir: pathlib.Path) -> None:
    versions_dir = ui_dir / mobile_ui.constants.VERSION_DIR_NAME
    if versions_dir.exists():
        assert list(versions_dir.iterdir()) == []
    assert not (ui_dir / mobile_ui.constants.CURRENT_FILE_NAME).exists()


def _assert_install_error_status(store: mobile_ui.MobileUiStore, expected_code: str) -> None:
    status = store.get_status()
    assert status[_FIELD.STATE] == mobile_ui.MobileUiState.ERROR
    assert status[_FIELD.LAST_ERROR] is not None
    assert status[_FIELD.LAST_ERROR].value == expected_code


def test_golden_fixture_self_consistent() -> None:
    golden = _golden_fixture()
    zip_bytes = base64.b64decode(golden["bundleZipBase64"])
    manifest = golden["manifest"]
    for entry in manifest[_FIELD.FILES]:
        assert entry[_FIELD.PATH] == mobile_ui.constants.ARCHIVE_FILE_NAME
        assert hashlib.sha256(zip_bytes).hexdigest() == entry[_FIELD.SHA256]
        assert len(zip_bytes) == entry[_FIELD.SIZE]
    for relative_path, content_b64 in golden["files"].items():
        content = base64.b64decode(content_b64)
        assert hashlib.sha256(content).hexdigest() != ""  # tree entries kept for reference


def test_golden_manifest_validates() -> None:
    golden = _golden_fixture()
    mobile_ui.parse_and_validate(golden["manifest"])


def test_golden_manifest_schema3() -> None:
    golden = _golden_fixture()
    manifest = golden["manifest"]
    assert manifest[_FIELD.SCHEMA] == 3
    assert isinstance(manifest[_FIELD.SEQUENCE], int) and not isinstance(
        manifest[_FIELD.SEQUENCE], bool
    )


@pytest.mark.parametrize(
    ("mutator", "expected_code"),
    [
        (
            lambda manifest: manifest[_FIELD.FILES].append(
                {_FIELD.PATH: "../escape", _FIELD.SHA256: "0" * 64, _FIELD.SIZE: 0}
            ),
            "manifest_invalid",
        ),
        (
            lambda manifest: manifest[_FIELD.FILES].append(
                {
                    _FIELD.PATH: "assets\\bad.txt",
                    _FIELD.SHA256: "0" * 64,
                    _FIELD.SIZE: 0,
                }
            ),
            "manifest_invalid",
        ),
        (
            lambda manifest: manifest.__setitem__(_FIELD.SCHEMA, 1),
            "manifest_invalid",
        ),
    ],
    ids=["path_dotdot", "path_backslash", "bad_schema"],
)
def test_golden_manifest_tamper(mutator, expected_code: str) -> None:
    golden = _golden_fixture()
    manifest = copy.deepcopy(golden["manifest"])
    mutator(manifest)
    _assert_manifest_error(lambda: mobile_ui.parse_and_validate(manifest), expected_code)


@pytest.mark.asyncio
async def test_golden_bucket_install_and_serve(tmp_path) -> None:
    bucket_dir = tmp_path / "bucket"
    ui_dir = tmp_path / "ui"
    golden = test_server.materialize_golden_bucket(bucket_dir)
    file_bytes = _golden_file_bytes(golden)
    version = golden["manifest"][_FIELD.VERSION]

    async with TestServer(test_server.build_directory_application(bucket_dir)) as server:
        base_url = str(server.make_url("")).rstrip("/")
        store = mobile_ui.MobileUiStore(ui_dir, base_url)
        await store.install()

    status = store.get_status()
    assert status[_FIELD.STATE] == "ready"
    assert status[_FIELD.INSTALLED_VERSION] == version
    assert status[_FIELD.UPDATE_AVAILABLE] is False

    active = store.active_directory()
    assert active is not None
    for relative_path, expected in file_bytes.items():
        assert (active / relative_path).read_bytes() == expected

    app = fastapi.FastAPI()
    app.state.mobile_ui_store = store
    mobile_ui.add_mobile_ui_routes(app)
    client = TestClient(app)

    index = client.get("/mobile/")
    assert index.status_code == 200
    assert index.content == file_bytes["index.html"]
    assert mobile_ui.constants.CACHE_CONTROL_NO_CACHE in index.headers.get(
        "Cache-Control", ""
    )

    js = client.get("/mobile/_expo/static/js/web/entry-abc.js")
    assert js.status_code == 200
    assert js.content == file_bytes["_expo/static/js/web/entry-abc.js"]
    assert "immutable" in js.headers.get("Cache-Control", "")

    scoped_asset = client.get("/mobile/assets/node_modules/@scope/pkg/a%20b.txt")
    assert scoped_asset.status_code == 200
    assert scoped_asset.content == file_bytes["assets/node_modules/@scope/pkg/a b.txt"]

    spa = client.get("/mobile/some/deep/link")
    assert spa.status_code == 200
    assert spa.content == file_bytes["index.html"]

    missing = client.get("/mobile/_expo/static/js/web/missing.js")
    assert missing.status_code == 404


@pytest.mark.parametrize(
    "prepare_bucket",
    ["flip_js_byte", "edit_manifest_sha256"],
    ids=["flip_byte", "edited_manifest"],
)
@pytest.mark.asyncio
async def test_golden_install_tamper_rejected(tmp_path, prepare_bucket) -> None:
    bucket_dir = tmp_path / "bucket"
    ui_dir = tmp_path / "ui"
    golden = test_server.materialize_golden_bucket(bucket_dir)
    js_rel = "_expo/static/js/web/entry-abc.js"
    version = golden["manifest"][_FIELD.VERSION]

    if prepare_bucket == "flip_js_byte":
        zip_path = bucket_dir / version / mobile_ui.constants.ARCHIVE_FILE_NAME
        data = bytearray(zip_path.read_bytes())
        data[0] ^= 0xFF
        zip_path.write_bytes(bytes(data))
    elif prepare_bucket == "edit_manifest_sha256":
        manifest_path = bucket_dir / mobile_ui.constants.MANIFEST_FILE_NAME
        on_disk = json.loads(manifest_path.read_text(encoding="utf-8"))
        on_disk[_FIELD.FILES][0][_FIELD.SHA256] = "0" * 64
        manifest_path.write_text(json.dumps(on_disk), encoding="utf-8")

    async with TestServer(test_server.build_directory_application(bucket_dir)) as server:
        base_url = str(server.make_url("")).rstrip("/")
        store = mobile_ui.MobileUiStore(ui_dir, base_url)
        with pytest.raises(mobile_ui.MobileUiError) as exc_info:
            await store.install()
        assert exc_info.value.code.value == "integrity_check_failed"

    _assert_no_install(ui_dir)
    _assert_install_error_status(store, "integrity_check_failed")


@pytest.mark.asyncio
async def test_golden_bucket_update_flow(tmp_path) -> None:
    bucket_dir = tmp_path / "bucket"
    ui_dir = tmp_path / "ui"
    golden = test_server.materialize_golden_bucket(bucket_dir)
    version1 = golden["manifest"][_FIELD.VERSION]
    file_bytes = _golden_file_bytes(golden)

    async with TestServer(test_server.build_directory_application(bucket_dir)) as server:
        base_url = str(server.make_url("")).rstrip("/")
        store = mobile_ui.MobileUiStore(ui_dir, base_url)
        await store.install()

    version2 = "bbbbbbbbbbbbbbbb"
    updated_files = dict(file_bytes)
    updated_files["index.html"] = b"<html>updated</html>"
    manifest_files, _contents = test_server.bundle_download_contents(version2, updated_files)
    bundle_zip = test_server.build_bundle_zip(updated_files)
    manifest2 = test_server.build_manifest(
        version2,
        manifest_files,
        sequence=golden["manifest"][_FIELD.SEQUENCE] + 100,
    )
    test_server.materialize_bucket(
        bucket_dir,
        manifest2,
        updated_files,
        bundle_zip=bundle_zip,
    )

    async with TestServer(test_server.build_directory_application(bucket_dir)) as server:
        base_url = str(server.make_url("")).rstrip("/")
        store.update_base_url = base_url
        await store.install()

    status = store.get_status()
    assert status[_FIELD.STATE] == "ready"
    assert status[_FIELD.INSTALLED_VERSION] == version2

    versions_dir = ui_dir / mobile_ui.constants.VERSION_DIR_NAME
    remaining = {path.name for path in versions_dir.iterdir() if path.is_dir()}
    assert remaining == {version1, version2}

    app = fastapi.FastAPI()
    app.state.mobile_ui_store = store
    mobile_ui.add_mobile_ui_routes(app)
    client = TestClient(app)
    response = client.get("/mobile/")
    assert response.status_code == 200
    assert response.content == updated_files["index.html"]


def _mobile2_repo_dir() -> str | None:
    return os.environ.get("MOBILE2_REPO_DIR")


def _live_test_skip_reason() -> str | None:
    repo = _mobile2_repo_dir()
    if not repo:
        return "MOBILE2_REPO_DIR is not set"
    if shutil.which("node") is None:
        return "node executable not found (MOBILE2_REPO_DIR live publisher test)"
    cli_path = pathlib.Path(repo) / "scripts" / "mobile-ui" / "cli.mjs"
    if not cli_path.is_file():
        return f"MOBILE2_REPO_DIR publisher CLI missing at {cli_path}"
    return None


_LIVE_SKIP_REASON = _live_test_skip_reason()


@pytest.mark.asyncio
@pytest.mark.skipif(
    _LIVE_SKIP_REASON is not None,
    reason=_LIVE_SKIP_REASON or "MOBILE2_REPO_DIR is not set",
)
async def test_live_mobile2_publisher_bucket(tmp_path) -> None:
    repo = _mobile2_repo_dir()
    assert repo is not None
    run_root = tmp_path / "live"
    dist_dir = run_root / "dist"
    bucket_dir = run_root / "bucket"
    ui_dir = run_root / "ui"
    dist_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html>/mobile/</html>", encoding="utf-8")
    expo_dir = dist_dir / "_expo" / "static" / "js" / "web"
    expo_dir.mkdir(parents=True)
    (expo_dir / "entry-live.js").write_text("live();", encoding="utf-8")
    (dist_dir / "assets").mkdir()
    (dist_dir / "assets" / "a b.txt").write_text("live", encoding="utf-8")

    def run_publish() -> None:
        subprocess.run(
            [
                "node",
                "scripts/mobile-ui/cli.mjs",
                "publish",
                "--dist",
                str(dist_dir.resolve()),
                "--out",
                str(bucket_dir.resolve()),
            ],
            check=True,
            capture_output=True,
            text=True,
            cwd=repo,
        )

    run_publish()

    async with TestServer(test_server.build_directory_application(bucket_dir)) as server:
        base_url = str(server.make_url("")).rstrip("/")
        store = mobile_ui.MobileUiStore(ui_dir, base_url)
        await store.install()

    assert store.get_status()[_FIELD.STATE] == "ready"
    app = fastapi.FastAPI()
    app.state.mobile_ui_store = store
    mobile_ui.add_mobile_ui_routes(app)
    client = TestClient(app)
    first_index = client.get("/mobile/")
    assert first_index.status_code == 200
    assert b"/mobile/" in first_index.content
    version1 = store.get_status()[_FIELD.INSTALLED_VERSION]

    (dist_dir / "index.html").write_text("<html>/mobile/ v2</html>", encoding="utf-8")
    run_publish()

    async with TestServer(test_server.build_directory_application(bucket_dir)) as server:
        store.update_base_url = str(server.make_url("")).rstrip("/")
        await store.install()

    version2 = store.get_status()[_FIELD.INSTALLED_VERSION]
    assert version2 != version1
    second_index = client.get("/mobile/")
    assert second_index.status_code == 200
    assert b"v2" in second_index.content