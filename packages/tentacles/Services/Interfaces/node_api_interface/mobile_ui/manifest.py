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

import re
import typing

try:
    import tentacles.Services.Interfaces.node_api_interface.mobile_ui.constants as constants
    import tentacles.Services.Interfaces.node_api_interface.mobile_ui.enums as enums
    import tentacles.Services.Interfaces.node_api_interface.mobile_ui.errors as errors
except ImportError:
    import mobile_ui.constants as constants  # type: ignore[no-redef]
    import mobile_ui.enums as enums  # type: ignore[no-redef]
    import mobile_ui.errors as errors  # type: ignore[no-redef]


class ManifestFile(typing.TypedDict):
    path: str
    sha256: str
    size: int


class Manifest(typing.TypedDict):
    schema: int
    sequence: int
    version: str
    files: list[ManifestFile]


class InstalledIdentity(typing.TypedDict):
    sequence: int
    version: str


_VERSION_RE = re.compile(constants.VERSION_PATTERN)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def validate_relative_path(path: str) -> None:
    if not path:
        raise errors.ManifestInvalidError("file path is empty")
    if path.startswith("/"):
        raise errors.ManifestInvalidError("file path must be relative")
    if "\\" in path:
        raise errors.ManifestInvalidError("file path must use forward slashes")
    if ":" in path:
        raise errors.ManifestInvalidError("file path must not contain ':'")
    if any(ord(character) == 0 for character in path):
        raise errors.ManifestInvalidError("file path must not contain NUL")
    segments = path.split("/")
    for segment in segments:
        if segment in ("", ".", ".."):
            raise errors.ManifestInvalidError("invalid path segment in file path")


def peek_installed_identity(raw: dict) -> InstalledIdentity | None:
    if not isinstance(raw, dict):
        return None
    field = enums.MobileUiJsonField
    sequence = raw.get(field.SEQUENCE)
    if isinstance(sequence, bool) or not isinstance(sequence, int):
        return None
    if sequence < constants.MIN_SEQUENCE or sequence > constants.MAX_SEQUENCE:
        return None
    version = raw.get(field.VERSION)
    if not isinstance(version, str) or not _VERSION_RE.fullmatch(version):
        return None
    return {field.SEQUENCE: sequence, field.VERSION: version}


def parse_and_validate(raw: dict) -> Manifest:
    if not isinstance(raw, dict):
        raise errors.ManifestInvalidError("manifest must be a JSON object")
    field = enums.MobileUiJsonField
    if raw.get(field.SCHEMA) != constants.MANIFEST_SCHEMA:
        raise errors.ManifestInvalidError("unsupported manifest schema")
    sequence = raw.get(field.SEQUENCE)
    if isinstance(sequence, bool) or not isinstance(sequence, int):
        raise errors.ManifestInvalidError("invalid manifest sequence")
    if sequence < constants.MIN_SEQUENCE or sequence > constants.MAX_SEQUENCE:
        raise errors.ManifestInvalidError("invalid manifest sequence")
    version = raw.get(field.VERSION)
    if not isinstance(version, str) or not _VERSION_RE.fullmatch(version):
        raise errors.ManifestInvalidError("invalid manifest version")
    files_raw = raw.get(field.FILES)
    if not isinstance(files_raw, list):
        raise errors.ManifestInvalidError("manifest files must be a list")
    if len(files_raw) != 1:
        raise errors.ManifestInvalidError("manifest must include exactly one archive file")

    files: list[ManifestFile] = []
    total_bytes = 0
    for entry in files_raw:
        if not isinstance(entry, dict):
            raise errors.ManifestInvalidError("manifest file entry must be an object")
        keys = set(entry.keys())
        if keys != {key.value for key in enums.MANIFEST_FILE_ENTRY_KEYS}:
            raise errors.ManifestInvalidError("manifest file entry has invalid keys")
        path = entry[field.PATH]
        sha256 = entry[field.SHA256]
        size = entry[field.SIZE]
        if not isinstance(path, str):
            raise errors.ManifestInvalidError("file path must be a string")
        validate_relative_path(path)
        if path != constants.ARCHIVE_FILE_NAME:
            raise errors.ManifestInvalidError(
                f"manifest archive must be named {constants.ARCHIVE_FILE_NAME}"
            )
        if not isinstance(sha256, str) or not _SHA256_RE.fullmatch(sha256):
            raise errors.ManifestInvalidError("invalid sha256 in manifest")
        if not isinstance(size, int) or size < 0:
            raise errors.ManifestInvalidError("invalid file size in manifest")
        total_bytes += size
        if total_bytes > constants.MAX_TOTAL_BYTES:
            raise errors.ManifestInvalidError("manifest total size exceeds cap")
        files.append(
            {field.PATH: path, field.SHA256: sha256, field.SIZE: size}
        )

    manifest: Manifest = {
        field.SCHEMA: constants.MANIFEST_SCHEMA,
        field.SEQUENCE: sequence,
        field.VERSION: version,
        field.FILES: files,
    }
    return manifest