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

import asyncio
import json
import os as os_module
import pathlib

import aiohttp.web as web
import mock
import pytest
from aiohttp.test_utils import TestServer

import octobot_commons.aiohttp_util as aiohttp_util
import tentacles.Services.Interfaces.node_api_interface.mobile_ui as mobile_ui
import tentacles.Services.Interfaces.node_api_interface.mobile_ui.constants as constants
import tentacles.Services.Interfaces.node_api_interface.mobile_ui.enums as enums
import tentacles.Services.Interfaces.node_api_interface.mobile_ui.errors as errors

_FIELD = enums.MobileUiJsonField

from . import mobile_ui_test_server as test_server


def _bundle_tree() -> dict[str, bytes]:
    return {
        "index.html": b"<html>mobile</html>",
        "_expo/static/js/web/entry-abc.js": b"console.log('entry');",
        "assets/logo.png": b"\x89PNG",
    }


def _bundle_files(version: str) -> tuple[list[dict], dict[tuple[str, str], bytes], dict[str, bytes]]:
    tree = _bundle_tree()
    files, contents = test_server.bundle_download_contents(version, tree)
    return files, contents, tree


def _bundle_files_for_tree(
    version: str,
    tree: dict[str, bytes],
) -> tuple[list[dict], dict[tuple[str, str], bytes]]:
    return test_server.bundle_download_contents(version, tree)


async def _run_with_server(state, coroutine):
    app = test_server.build_application(state)
    async with TestServer(app) as server:
        base_url = str(server.make_url("")).rstrip("/")
        return await coroutine(base_url)


@pytest.mark.asyncio
async def test_first_install(tmp_path):
    version = "abcd1234abcd1234"
    files, contents, tree = _bundle_files(version)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files)
    state.file_contents = contents

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        await store.install()
        status = store.get_status()
        assert status[_FIELD.STATE] == enums.MobileUiState.READY
        assert status[_FIELD.INSTALLED_VERSION] == version
        active = store.active_directory()
        assert active is not None
        assert (active / "index.html").read_bytes() == tree["index.html"]
        assert (tmp_path / "current.json").read_text(encoding="utf-8") == json.dumps(
            {_FIELD.VERSION: version}, separators=(",", ":")
        )

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_install_uses_certify_aiohttp_client_session(tmp_path):
    version = "abcd1234abcd1234"
    files, contents, _tree = _bundle_files(version)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files)
    state.file_contents = contents

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        with mock.patch.object(
            aiohttp_util,
            "certify_aiohttp_client_session",
            wraps=aiohttp_util.certify_aiohttp_client_session,
        ) as certify_mock:
            await store.install()
        assert certify_mock.call_count >= 1
        assert store.get_status()[_FIELD.STATE] == enums.MobileUiState.READY

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_second_install_same_version_skips_downloads(tmp_path):
    version = "abcd1234abcd1234"
    files, contents, _tree = _bundle_files(version)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files)
    state.file_contents = contents

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        await store.install()
        state.reset_requests()
        await store.install()
        assert state.file_requests == []

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_new_version_reuses_unchanged_archive(tmp_path):
    version1 = "1111111111111111"
    version2 = "2222222222222222"
    index = b"<html>v</html>"
    js = b"same-js"
    tree = {
        "index.html": index,
        "_expo/static/js/web/entry-abc.js": js,
    }
    files1, contents1 = _bundle_files_for_tree(version1, tree)
    files2, contents2 = _bundle_files_for_tree(version2, tree)
    assert files1[0][_FIELD.SHA256] == files2[0][_FIELD.SHA256]
    state = test_server.MobileUiTestServerState()
    state.file_contents = {**contents1, **contents2}

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        state.manifest = test_server.build_manifest(version1, files1, sequence=10_000)
        await store.install()
        state.manifest = test_server.build_manifest(version2, files2, sequence=10_001)
        state.reset_requests()
        await store.install()
        assert constants.ARCHIVE_FILE_NAME not in state.file_requests

    await _run_with_server(state, run)



@pytest.mark.asyncio
async def test_tampered_file_keeps_previous_version(tmp_path):
    version1 = "aaaaaaaaaaaaaaaa"
    version2 = "bbbbbbbbbbbbbbbb"
    files1, contents1, _tree1 = _bundle_files(version1)
    tree2 = {
        "index.html": b"<html>two</html>",
        "_expo/static/js/web/entry-abc.js": b"tampered",
        "assets/logo.png": _bundle_tree()["assets/logo.png"],
    }
    files2, contents2 = _bundle_files_for_tree(version2, tree2)
    state = test_server.MobileUiTestServerState()
    state.file_contents = {**contents1, **contents2}

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        state.manifest = test_server.build_manifest(version1, files1)
        await store.install()
        before = (tmp_path / "current.json").read_text(encoding="utf-8")
        state.manifest = test_server.build_manifest(version2, files2)
        state.file_contents[(version2, constants.ARCHIVE_FILE_NAME)] = b"not-a-valid-zip"
        with pytest.raises(errors.FileIntegrityError) as exc_info:
            await store.install()
        message = exc_info.value.message
        assert "expected_size=" in message
        assert "got_size=" in message
        assert "expected_sha=" in message
        assert "got_sha=" in message
        assert (tmp_path / "current.json").read_text(encoding="utf-8") == before
        assert not any(
            path.name.startswith(mobile_ui.constants.TMP_DIR_PREFIX)
            for path in tmp_path.iterdir()
        )

    await _run_with_server(state, run)



@pytest.mark.asyncio
async def test_manifest_404(tmp_path):
    state = test_server.MobileUiTestServerState()
    state.fail_manifest = True

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        with pytest.raises(errors.ManifestFetchError):
            await store.install()

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_manifest_unreachable_keeps_ready(tmp_path):
    version = "cccccccccccccccc"
    files, contents, _tree = _bundle_files(version)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files)
    state.file_contents = contents

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        await store.install()
        state.fail_manifest = True
        await store._run_install()
        status = store.get_status()
        assert status[_FIELD.STATE] == enums.MobileUiState.READY
        assert status[_FIELD.LAST_ERROR] == enums.MobileUiErrorCode.MANIFEST_FETCH_FAILED

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_unconfigured_store(tmp_path):
    store = mobile_ui.MobileUiStore(tmp_path, "")
    assert store.get_status()[_FIELD.STATE] == enums.MobileUiState.NOT_CONFIGURED
    with pytest.raises(errors.MobileUiNotConfiguredError):
        await store.install()


@pytest.mark.asyncio
async def test_disallowed_update_url_not_configured(tmp_path):
    store = mobile_ui.MobileUiStore(tmp_path, "http://evil.example/embed")
    assert store.get_status()[_FIELD.STATE] == enums.MobileUiState.NOT_CONFIGURED
    with pytest.raises(errors.MobileUiNotConfiguredError):
        await store.install()


@pytest.mark.asyncio
async def test_html_response_for_archive_rejected(tmp_path):
    version = "dddddddddddddddd"
    tree = {"index.html": b"<html></html>"}
    files, contents = _bundle_files_for_tree(version, tree)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files)
    state.file_contents = contents

    async def file_handler(request: web.Request) -> web.Response:
        version_name = request.match_info["version"]
        path = request.match_info["path"]
        if path == constants.ARCHIVE_FILE_NAME:
            return web.Response(body=b"<html>err</html>", content_type="text/html")
        content = state.file_contents.get((version_name, path))
        if content is None:
            raise web.HTTPNotFound()
        return web.Response(body=content)

    async def run(_base_url: str):
        app = web.Application()
        app.router.add_get(
            f"/{constants.MANIFEST_FILE_NAME}",
            lambda _request: web.json_response(state.manifest),
        )
        app.router.add_get("/{version}/{path:.+}", file_handler)
        async with TestServer(app) as server:
            url = str(server.make_url("")).rstrip("/")
            store = mobile_ui.MobileUiStore(tmp_path, url)
            with pytest.raises(errors.FileDownloadError):
                await store.install()

    await run("")


@pytest.mark.asyncio
async def test_start_install_concurrent_single_task(tmp_path):
    version = "eeeeeeeeeeeeeeee"
    files, contents, _tree = _bundle_files(version)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files)
    state.file_contents = contents

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        status1 = store.start_install()
        status2 = store.start_install()
        assert status1[_FIELD.STATE] == enums.MobileUiState.INSTALLING
        assert status2[_FIELD.STATE] == enums.MobileUiState.INSTALLING
        if store._install_task is not None:
            await store._install_task
        assert store.get_status()[_FIELD.STATE] == enums.MobileUiState.READY

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_prune_keeps_active_and_previous(tmp_path):
    versions = [
        "ffffffffffffffff",
        "0000000000000000",
        "8888888888888888",
    ]
    state = test_server.MobileUiTestServerState()

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        for version in versions:
            files, contents, _tree = _bundle_files(version)
            state.manifest = test_server.build_manifest(version, files)
            for key, value in contents.items():
                state.file_contents[key] = value
            await store.install()
        versions_dir = tmp_path / mobile_ui.constants.VERSION_DIR_NAME
        remaining = {path.name for path in versions_dir.iterdir() if path.is_dir()}
        assert remaining == {"0000000000000000", "8888888888888888"}

    await _run_with_server(state, run)


def test_active_directory_rejects_bad_current_json(tmp_path):
    store = mobile_ui.MobileUiStore(tmp_path, "http://example")
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / mobile_ui.constants.CURRENT_FILE_NAME).write_text(
        json.dumps({_FIELD.VERSION: "../x"}), encoding="utf-8"
    )
    assert store.active_directory() is None


def test_active_directory_requires_manifest(tmp_path):
    store = mobile_ui.MobileUiStore(tmp_path, "http://example")
    version = "ffffffffffffffff"
    version_dir = tmp_path / mobile_ui.constants.VERSION_DIR_NAME / version
    version_dir.mkdir(parents=True)
    (version_dir / "index.html").write_text("x", encoding="utf-8")
    (tmp_path / mobile_ui.constants.CURRENT_FILE_NAME).write_text(
        json.dumps({_FIELD.VERSION: version}), encoding="utf-8"
    )
    assert store.active_directory() is None


@pytest.mark.asyncio
async def test_rollback_lower_sequence_rejected(tmp_path):
    version1 = "1111111111111111"
    version2 = "2222222222222222"
    files1, contents1, _tree1 = _bundle_files(version1)
    files2, contents2, _tree2 = _bundle_files(version2)
    state = test_server.MobileUiTestServerState()
    state.file_contents = {**contents1, **contents2}

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        state.manifest = test_server.build_manifest(version1, files1, sequence=100
        )
        await store.install()
        before_current = (tmp_path / mobile_ui.constants.CURRENT_FILE_NAME).read_text(
            encoding="utf-8"
        )
        latest_before = store.latest_version
        state.manifest = test_server.build_manifest(version2, files2, sequence=99
        )
        state.reset_requests()
        with pytest.raises(Exception) as exc_info:
            await store.install()
        assert exc_info.value.code == "rollback_rejected"
        assert store.last_error == enums.MobileUiErrorCode.ROLLBACK_REJECTED
        assert (tmp_path / mobile_ui.constants.CURRENT_FILE_NAME).read_text(
            encoding="utf-8"
        ) == before_current
        assert store.latest_version == latest_before

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_rollback_equal_sequence_different_version(tmp_path):
    version1 = "aaaaaaaaaaaaaaaa"
    version2 = "bbbbbbbbbbbbbbbb"
    files1, contents1, _tree1 = _bundle_files(version1)
    files2, contents2, _tree2 = _bundle_files(version2)
    state = test_server.MobileUiTestServerState()
    state.file_contents = {**contents1, **contents2}

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        state.manifest = test_server.build_manifest(version1, files1, sequence=200
        )
        await store.install()
        state.manifest = test_server.build_manifest(version2, files2, sequence=200
        )
        with pytest.raises(Exception) as exc_info:
            await store.install()
        assert exc_info.value.code == "rollback_rejected"

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_equal_sequence_same_version_skips(tmp_path):
    version = "cccccccccccccccc"
    files, contents, _tree = _bundle_files(version)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files, sequence=300
    )
    state.file_contents = contents

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        await store.install()
        state.reset_requests()
        await store.install()
        assert state.file_requests == []

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_higher_sequence_installs(tmp_path):
    version1 = "dddddddddddddddd"
    version2 = "eeeeeeeeeeeeeeee"
    files1, contents1, _tree1 = _bundle_files(version1)
    files2, contents2, _tree2 = _bundle_files(version2)
    state = test_server.MobileUiTestServerState()
    state.file_contents = {**contents1, **contents2}

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        state.manifest = test_server.build_manifest(version1, files1, sequence=400
        )
        await store.install()
        state.manifest = test_server.build_manifest(version2, files2, sequence=500
        )
        await store.install()
        assert store.get_status()[_FIELD.INSTALLED_VERSION] == version2

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_check_for_update_newer_manifest(tmp_path):
    version1 = "ffffffffffffffff"
    version2 = "0000000000000001"
    files1, contents1, _tree1 = _bundle_files(version1)
    files2, contents2, _tree2 = _bundle_files(version2)
    state = test_server.MobileUiTestServerState()
    state.file_contents = {**contents1, **contents2}

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        state.manifest = test_server.build_manifest(version1, files1, sequence=600
        )
        await store.install()
        versions_before = list(
            (tmp_path / mobile_ui.constants.VERSION_DIR_NAME).iterdir()
        )
        state.manifest = test_server.build_manifest(version2, files2, sequence=700
        )
        state.reset_requests()
        status = await store.check_for_update()
        assert status[_FIELD.UPDATE_AVAILABLE] is True
        assert status[_FIELD.LATEST_VERSION] == version2
        assert status[_FIELD.INSTALLED_VERSION] == version1
        assert status[_FIELD.LAST_ERROR] is None
        assert state.file_requests == []
        versions_after = list(
            (tmp_path / mobile_ui.constants.VERSION_DIR_NAME).iterdir()
        )
        assert versions_before == versions_after

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_check_for_update_same_version(tmp_path):
    version = "1212121212121212"
    files, contents, _tree = _bundle_files(version)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files, sequence=800
    )
    state.file_contents = contents

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        await store.install()
        status = await store.check_for_update()
        assert status[_FIELD.UPDATE_AVAILABLE] is False
        assert status[_FIELD.LAST_ERROR] is None

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_check_unreachable_manifest(tmp_path):
    version = "3434343434343434"
    files, contents, _tree = _bundle_files(version)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files)
    state.file_contents = contents

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        await store.install()
        state.fail_manifest = True
        status = await store.check_for_update()
        assert status[_FIELD.STATE] == enums.MobileUiState.READY
        assert status[_FIELD.LAST_ERROR] == enums.MobileUiErrorCode.MANIFEST_FETCH_FAILED

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_check_while_install_running(tmp_path):
    version = "7878787878787878"
    files, contents, _tree = _bundle_files(version)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files)
    state.file_contents = contents

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        store.start_install()
        assert store._install_task is not None
        status = await store.check_for_update()
        assert status[_FIELD.STATE] == enums.MobileUiState.INSTALLING
        if store._install_task is not None:
            await store._install_task

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_check_unconfigured(tmp_path):
    store = mobile_ui.MobileUiStore(tmp_path, "")
    status = await store.check_for_update()
    assert status[_FIELD.STATE] == enums.MobileUiState.NOT_CONFIGURED


@pytest.mark.asyncio
async def test_check_not_installed_sets_latest(tmp_path):
    version = "9090909090909090"
    files, contents, _tree = _bundle_files(version)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files, sequence=1000)
    state.file_contents = contents

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        status = await store.check_for_update()
        assert status[_FIELD.STATE] == enums.MobileUiState.NOT_INSTALLED
        assert status[_FIELD.LATEST_VERSION] == version

    await _run_with_server(state, run)



@pytest.mark.asyncio
async def test_schema1_installed_does_not_block_install(tmp_path):
    version_old = "efefefefefefefef"
    version_new = "1212121212131212"
    files_old, contents_old, _tree_old = _bundle_files(version_old)
    files_new, contents_new, _tree_new = _bundle_files(version_new)
    state = test_server.MobileUiTestServerState()
    state.file_contents = {**contents_old, **contents_new}

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        state.manifest = test_server.build_manifest(version_old, files_old, sequence=1100
        )
        await store.install()
        active = store.active_directory()
        assert active is not None
        schema1 = {
            _FIELD.SCHEMA: 1,
            _FIELD.VERSION: version_old,
            _FIELD.FILES: files_old,
            "signature": "x",
        }
        (active / mobile_ui.constants.INSTALLED_MANIFEST_FILE_NAME).write_text(
            json.dumps(schema1), encoding="utf-8"
        )
        state.manifest = test_server.build_manifest(version_new, files_new, sequence=1200
        )
        await store.install()
        assert store.get_status()[_FIELD.INSTALLED_VERSION] == version_new

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_schema2_installed_manifest_peek_blocks_rollback(tmp_path):
    version_old = "abababababababab"
    version_new = "bcbcbcbcbcbcbcbc"
    files_old, contents_old, _tree_old = _bundle_files(version_old)
    files_new, contents_new, _tree_new = _bundle_files(version_new)
    state = test_server.MobileUiTestServerState()
    state.file_contents = {**contents_old, **contents_new}

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        state.manifest = test_server.build_manifest(version_old, files_old, sequence=12_000)
        await store.install()
        active = store.active_directory()
        assert active is not None
        schema2_manifest = {
            _FIELD.SCHEMA: 2,
            _FIELD.SEQUENCE: 12_000,
            _FIELD.VERSION: version_old,
            _FIELD.FILES: [
                {
                    _FIELD.PATH: "index.html",
                    _FIELD.SHA256: "a" * 64,
                    _FIELD.SIZE: 1,
                },
            ],
        }
        (active / constants.INSTALLED_MANIFEST_FILE_NAME).write_text(
            json.dumps(schema2_manifest),
            encoding="utf-8",
        )
        state.manifest = test_server.build_manifest(version_new, files_new, sequence=11_999)
        with pytest.raises(errors.ManifestRollbackError):
            await store.install()

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_schema2_installed_manifest_peek_allows_newer_install(tmp_path):
    version_old = "cacacacacacacaca"
    version_new = "dcdcdcdcdcdcdcdc"
    files_old, contents_old, _tree_old = _bundle_files(version_old)
    files_new, contents_new, _tree_new = _bundle_files(version_new)
    state = test_server.MobileUiTestServerState()
    state.file_contents = {**contents_old, **contents_new}

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        state.manifest = test_server.build_manifest(version_old, files_old, sequence=13_000)
        await store.install()
        active = store.active_directory()
        assert active is not None
        schema2_manifest = {
            _FIELD.SCHEMA: 2,
            _FIELD.SEQUENCE: 13_000,
            _FIELD.VERSION: version_old,
            _FIELD.FILES: [
                {
                    _FIELD.PATH: "index.html",
                    _FIELD.SHA256: "b" * 64,
                    _FIELD.SIZE: 1,
                },
            ],
        }
        (active / constants.INSTALLED_MANIFEST_FILE_NAME).write_text(
            json.dumps(schema2_manifest),
            encoding="utf-8",
        )
        state.manifest = test_server.build_manifest(version_new, files_new, sequence=13_001)
        await store.install()
        assert store.get_status()[_FIELD.INSTALLED_VERSION] == version_new

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_zip_without_index_html_fails_validation(tmp_path):
    version = "e1e1e1e1e1e1e1e1"
    tree = {"only.js": b"console.log(1)"}
    files, contents = _bundle_files_for_tree(version, tree)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files)
    state.file_contents = contents

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        with pytest.raises(errors.MobileUiInstallError, match="failed validation"):
            await store.install()
        assert not any(
            path.name.startswith(constants.TMP_DIR_PREFIX)
            for path in tmp_path.iterdir()
            if path.is_dir()
        )

    await _run_with_server(state, run)


def test_build_file_download_url_keeps_at_sign_encoded():
    scoped_path = (
        "assets/__node_modules/@expo-google-fonts/dm-mono/"
        "400Regular/DMMono_400Regular.ttf"
    )
    download_url = mobile_ui.build_file_download_url(
        "https://example.test/embed",
        "abcd1234abcd1234",
        scoped_path,
    )
    assert "%40expo-google-fonts" in download_url.raw_path
    assert "@expo-google-fonts" not in download_url.raw_path


@pytest.mark.asyncio
async def test_install_extracts_paths_with_at_sign(tmp_path):
    version = "a1a1a1a1a1a1a1a1"
    index = b"<html>mobile</html>"
    font = b"font-bytes"
    font_path = (
        "assets/__node_modules/@expo-google-fonts/dm-mono/"
        "400Regular/DMMono_400Regular.ttf"
    )
    tree = {"index.html": index, font_path: font}
    files, contents = _bundle_files_for_tree(version, tree)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files)
    state.file_contents = contents

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        await store.install()
        status = store.get_status()
        assert status[_FIELD.STATE] == enums.MobileUiState.READY
        active = store.active_directory()
        assert active is not None
        assert (active / font_path).read_bytes() == font

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_promote_replace_access_denied_uses_copytree_fallback(tmp_path):
    version = "cccccccccccccccc"
    files, contents, tree = _bundle_files(version)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files)
    state.file_contents = contents

    original_replace = os_module.replace

    def promote_replace_fails(src, dst):
        source = pathlib.Path(src)
        destination = pathlib.Path(dst)
        if (
            source.name.startswith(constants.TMP_DIR_PREFIX)
            and destination.parent.name == constants.VERSION_DIR_NAME
        ):
            raise PermissionError(13, "Permission denied")
        return original_replace(src, dst)

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        with mock.patch(
            "tentacles.Services.Interfaces.node_api_interface.mobile_ui.store.os.replace",
            side_effect=promote_replace_fails,
        ):
            with mock.patch(
                "tentacles.Services.Interfaces.node_api_interface.mobile_ui.store.asyncio.sleep",
                new=mock.AsyncMock(),
            ):
                await store.install()
        status = store.get_status()
        assert status[_FIELD.STATE] == enums.MobileUiState.READY
        assert status[_FIELD.INSTALLED_VERSION] == version
        active = store.active_directory()
        assert active is not None
        assert (active / "index.html").read_bytes() == tree["index.html"]

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_failed_update_keeps_prior_version_ready_with_last_error(tmp_path):
    version1 = "dddddddddddddddd"
    version2 = "eeeeeeeeeeeeeeee"
    files1, contents1, _tree1 = _bundle_files(version1)
    tree2 = {
        "index.html": b"<html>two</html>",
        "_expo/static/js/web/entry-abc.js": b"console.log(2);",
        "assets/logo.png": _bundle_tree()["assets/logo.png"],
    }
    files2, contents2 = _bundle_files_for_tree(version2, tree2)
    state = test_server.MobileUiTestServerState()
    state.file_contents = {**contents1, **contents2}

    async def fail_promote(tmp_dir, version_dir):
        raise errors.MobileUiInstallError("promote blocked for test")

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        state.manifest = test_server.build_manifest(version1, files1, sequence=20_000)
        await store.install()
        state.manifest = test_server.build_manifest(version2, files2, sequence=20_001)
        with mock.patch(
            "tentacles.Services.Interfaces.node_api_interface.mobile_ui.store._promote_tmp_dir",
            side_effect=fail_promote,
        ):
            with pytest.raises(errors.MobileUiInstallError):
                await store.install()
        status = store.get_status()
        assert status[_FIELD.STATE] == enums.MobileUiState.READY
        assert status[_FIELD.LAST_ERROR] == enums.MobileUiErrorCode.INSTALL_FAILED
        assert status[_FIELD.INSTALLED_VERSION] == version1

    await _run_with_server(state, run)


@pytest.mark.asyncio
async def test_download_error_message_includes_path_and_cause(tmp_path):
    version = "b2b2b2b2b2b2b2b2"
    tree = {"index.html": b"<html>mobile</html>"}
    files, _contents = _bundle_files_for_tree(version, tree)
    state = test_server.MobileUiTestServerState()
    state.manifest = test_server.build_manifest(version, files)
    state.file_contents = {}

    async def run(base_url: str):
        store = mobile_ui.MobileUiStore(tmp_path, base_url)
        with pytest.raises(errors.FileDownloadError) as exc_info:
            await store.install()
        message = exc_info.value.message
        assert f"path={constants.ARCHIVE_FILE_NAME}" in message
        assert "cause=ClientResponseError" in message

    await _run_with_server(state, run)
