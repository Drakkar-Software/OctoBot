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
import base64
import hashlib
import io
import json
import mimetypes
import os
import pathlib
import zipfile

import aiohttp.web as web

import tentacles.Services.Interfaces.node_api_interface.mobile_ui.constants as constants
import tentacles.Services.Interfaces.node_api_interface.mobile_ui.enums as enums

DEFAULT_TEST_SEQUENCE = 1_700_000_000
_next_test_sequence = DEFAULT_TEST_SEQUENCE


def file_entry(path: str, content: bytes) -> dict:
    field = enums.MobileUiJsonField
    return {
        field.PATH: path,
        field.SHA256: hashlib.sha256(content).hexdigest(),
        field.SIZE: len(content),
    }


def build_bundle_zip(tree_files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for relative_path in sorted(tree_files.keys()):
            archive.writestr(relative_path, tree_files[relative_path])
    return buffer.getvalue()


def pack_bundle_manifest_files(tree_files: dict[str, bytes]) -> list[dict]:
    zip_bytes = build_bundle_zip(tree_files)
    return [file_entry(constants.ARCHIVE_FILE_NAME, zip_bytes)]


def bundle_download_contents(
    version: str,
    tree_files: dict[str, bytes],
) -> tuple[list[dict], dict[tuple[str, str], bytes]]:
    zip_bytes = build_bundle_zip(tree_files)
    files = [file_entry(constants.ARCHIVE_FILE_NAME, zip_bytes)]
    contents = {(version, constants.ARCHIVE_FILE_NAME): zip_bytes}
    return files, contents


def build_manifest(
    version: str,
    files: list[dict],
    *,
    sequence: int | None = None,
) -> dict:
    global _next_test_sequence
    if sequence is None:
        sequence = _next_test_sequence
        _next_test_sequence += 1
    field = enums.MobileUiJsonField
    return {
        field.SCHEMA: constants.MANIFEST_SCHEMA,
        field.SEQUENCE: sequence,
        field.VERSION: version,
        field.FILES: files,
    }


class MobileUiTestServerState:
    def __init__(self) -> None:
        self.file_requests: list[str] = []
        self.manifest_requests = 0
        self.manifest: dict = {}
        self.file_contents: dict[tuple[str, str], bytes] = {}
        self.fail_manifest = False
        self.manifest_delay_seconds = 0.0

    def reset_requests(self) -> None:
        self.file_requests = []
        self.manifest_requests = 0


def build_application(state: MobileUiTestServerState) -> web.Application:
    async def manifest_handler(_request: web.Request) -> web.Response:
        if state.fail_manifest:
            raise web.HTTPNotFound()
        state.manifest_requests += 1
        if state.manifest_delay_seconds > 0:
            await asyncio.sleep(state.manifest_delay_seconds)
        return web.json_response(state.manifest)

    async def file_handler(request: web.Request) -> web.Response:
        version = request.match_info["version"]
        path = request.match_info["path"]
        state.file_requests.append(path)
        content = state.file_contents.get((version, path))
        if content is None:
            raise web.HTTPNotFound()
        if path.endswith(".html"):
            content_type = "text/html"
        elif path.endswith(".js"):
            content_type = "text/javascript"
        elif path.endswith(".png"):
            content_type = "image/png"
        else:
            content_type = "application/octet-stream"
        return web.Response(body=content, content_type=content_type)

    app = web.Application()
    app.router.add_get(f"/{constants.MANIFEST_FILE_NAME}", manifest_handler)
    app.router.add_get("/{version}/{path:.+}", file_handler)
    return app


_GOLDEN_FIXTURE_DIR = os.path.dirname(os.path.abspath(__file__))
GOLDEN_BUCKET_FIXTURE_PATH = os.path.join(
    _GOLDEN_FIXTURE_DIR, "fixtures", "mobile2_golden_bucket.json"
)


def load_golden_bucket() -> dict:
    with open(GOLDEN_BUCKET_FIXTURE_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def materialize_bucket(
    root: pathlib.Path,
    manifest: dict,
    files: dict[str, bytes],
    *,
    bundle_zip: bytes | None = None,
) -> None:
    root.mkdir(parents=True, exist_ok=True)
    manifest_path = root / constants.MANIFEST_FILE_NAME
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    version = manifest[enums.MobileUiJsonField.VERSION]
    for relative_path, content in files.items():
        target = root / version / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    if bundle_zip is not None:
        archive_path = root / version / constants.ARCHIVE_FILE_NAME
        archive_path.write_bytes(bundle_zip)


def materialize_golden_bucket(root: pathlib.Path) -> dict:
    golden = load_golden_bucket()
    decoded_files: dict[str, bytes] = {}
    for relative_path, content_b64 in golden["files"].items():
        decoded_files[relative_path] = base64.b64decode(content_b64)
    bundle_zip = base64.b64decode(golden["bundleZipBase64"])
    materialize_bucket(root, golden["manifest"], decoded_files, bundle_zip=bundle_zip)
    return golden


def build_directory_application(root: pathlib.Path) -> web.Application:
    root_resolved = root.resolve()

    async def manifest_handler(_request: web.Request) -> web.Response:
        manifest_path = root / constants.MANIFEST_FILE_NAME
        if not manifest_path.is_file():
            raise web.HTTPNotFound()
        return web.json_response(json.loads(manifest_path.read_text(encoding="utf-8")))

    async def file_handler(request: web.Request) -> web.Response:
        version = request.match_info["version"]
        path = request.match_info["path"]
        target = (root / version / path).resolve()
        if not target.is_relative_to(root_resolved):
            raise web.HTTPNotFound()
        if not target.is_file():
            raise web.HTTPNotFound()
        content = target.read_bytes()
        guessed, _encoding = mimetypes.guess_type(str(target))
        content_type = guessed or "application/octet-stream"
        return web.Response(body=content, content_type=content_type)

    app = web.Application()
    app.router.add_get(f"/{constants.MANIFEST_FILE_NAME}", manifest_handler)
    app.router.add_get("/{version}/{path:.+}", file_handler)
    return app