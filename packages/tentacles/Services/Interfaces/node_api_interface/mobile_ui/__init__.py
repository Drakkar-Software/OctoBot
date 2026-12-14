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

try:
    import tentacles.Services.Interfaces.node_api_interface.mobile_ui.constants as constants
    import tentacles.Services.Interfaces.node_api_interface.mobile_ui.enums as enums
    import tentacles.Services.Interfaces.node_api_interface.mobile_ui.errors as errors
    import tentacles.Services.Interfaces.node_api_interface.mobile_ui.archive as archive
    import tentacles.Services.Interfaces.node_api_interface.mobile_ui.manifest as manifest
    import tentacles.Services.Interfaces.node_api_interface.mobile_ui.store as store
    import tentacles.Services.Interfaces.node_api_interface.mobile_ui.serving as serving
except ImportError:
    from . import archive  # type: ignore[no-redef]
    from . import constants  # type: ignore[no-redef]
    from . import enums  # type: ignore[no-redef]
    from . import errors  # type: ignore[no-redef]
    from . import manifest  # type: ignore[no-redef]
    from . import store  # type: ignore[no-redef]
    from . import serving  # type: ignore[no-redef]

MobileUiError = errors.MobileUiError
MobileUiNotConfiguredError = errors.MobileUiNotConfiguredError
ManifestFetchError = errors.ManifestFetchError
ManifestInvalidError = errors.ManifestInvalidError
FileDownloadError = errors.FileDownloadError
FileIntegrityError = errors.FileIntegrityError
MobileUiInstallError = errors.MobileUiInstallError
ManifestRollbackError = errors.ManifestRollbackError

MobileUiState = enums.MobileUiState
MobileUiErrorCode = enums.MobileUiErrorCode
MobileUiJsonField = enums.MobileUiJsonField
MANIFEST_FILE_ENTRY_KEYS = enums.MANIFEST_FILE_ENTRY_KEYS

Manifest = manifest.Manifest
ManifestFile = manifest.ManifestFile
parse_and_validate = manifest.parse_and_validate
peek_installed_identity = manifest.peek_installed_identity
validate_relative_path = manifest.validate_relative_path
extract_bundle_zip = archive.extract_bundle_zip
is_allowed_update_base_url = store.is_allowed_update_base_url
build_file_download_url = store.build_file_download_url

MobileUiStore = store.MobileUiStore
MobileUiStatus = store.MobileUiStatus
build_default_store = store.build_default_store

add_mobile_ui_routes = serving.add_mobile_ui_routes
