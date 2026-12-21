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

import pathlib
import zipfile

try:
    import tentacles.Services.Interfaces.node_api_interface.mobile_ui.constants as constants
    import tentacles.Services.Interfaces.node_api_interface.mobile_ui.errors as errors
    import tentacles.Services.Interfaces.node_api_interface.mobile_ui.manifest as manifest_module
except ImportError:
    import mobile_ui.constants as constants  # type: ignore[no-redef]
    import mobile_ui.errors as errors  # type: ignore[no-redef]
    import mobile_ui.manifest as manifest_module  # type: ignore[no-redef]

# ZIP general-purpose bit 0: member is encrypted (PKWARE).
ZIP_FLAG_ENCRYPTED = 0x1


def _resolve_safe_member_destination(
    info: zipfile.ZipInfo,
    dest_dir: pathlib.Path,
    dest_resolved: pathlib.Path,
) -> pathlib.Path:
    # Normalize Windows separators so all checks use forward slashes.
    name = info.filename.replace("\\", "/")
    # Reject absolute zip paths.
    if name.startswith("/"):
        raise errors.MobileUiInstallError(
            f"bundle archive entry must be relative path={name}"
        )
    # Reject a nested bundle.zip (install archive must not contain itself).
    if name == constants.ARCHIVE_FILE_NAME:
        raise errors.MobileUiInstallError(
            "bundle archive must not contain bundle.zip member"
        )
    # Shared relative-path rules (no traversal segments, ":", NUL, backslash).
    try:
        manifest_module.validate_relative_path(name)
    except errors.ManifestInvalidError as exc:
        raise errors.MobileUiInstallError(
            f"bundle archive entry has invalid path path={name}: {exc.message}"
        ) from exc
    # Reject password-encrypted zip members.
    if info.flag_bits & ZIP_FLAG_ENCRYPTED:
        raise errors.MobileUiInstallError(
            f"bundle archive entry is encrypted path={name}"
        )
    # Resolve and reject paths that escape dest_dir (Zip Slip).
    destination = (dest_dir / name).resolve()
    if not destination.is_relative_to(dest_resolved):
        raise errors.MobileUiInstallError(
            f"bundle archive entry escapes destination path={name}"
        )
    return destination


def extract_bundle_zip(zip_path: pathlib.Path, dest_dir: pathlib.Path) -> None:
    dest_resolved = dest_dir.resolve()
    if not zip_path.is_file():
        raise errors.MobileUiInstallError("bundle archive is missing after download")

    member_count = 0
    uncompressed_total = 0

    with zipfile.ZipFile(zip_path, "r") as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            member_count += 1
            if member_count > constants.MAX_FILES:
                raise errors.MobileUiInstallError(
                    "bundle archive contains too many files"
                )

            destination = _resolve_safe_member_destination(
                info, dest_dir, dest_resolved
            )

            uncompressed_total += info.file_size
            if uncompressed_total > constants.MAX_TOTAL_BYTES:
                raise errors.MobileUiInstallError(
                    "bundle archive uncompressed size exceeds cap"
                )

            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info, "r") as source, destination.open("wb") as output:
                while True:
                    chunk = source.read(65536)
                    if not chunk:
                        break
                    output.write(chunk)