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

import io
import pathlib
import zipfile

import mock
import pytest

import tentacles.Services.Interfaces.node_api_interface.mobile_ui as mobile_ui
import tentacles.Services.Interfaces.node_api_interface.mobile_ui.archive as archive_module
import tentacles.Services.Interfaces.node_api_interface.mobile_ui.constants as constants
import tentacles.Services.Interfaces.node_api_interface.mobile_ui.errors as errors

from . import mobile_ui_test_server as test_server


class TestExtractBundleZip:
    def test_extracts_index_html(self, tmp_path: pathlib.Path) -> None:
        tree = {"index.html": b"<html>ok</html>"}
        zip_bytes = test_server.build_bundle_zip(tree)
        zip_path = tmp_path / constants.ARCHIVE_FILE_NAME
        zip_path.write_bytes(zip_bytes)
        mobile_ui.extract_bundle_zip(zip_path, tmp_path)
        assert (tmp_path / "index.html").read_bytes() == tree["index.html"]

    def test_rejects_zip_slip(self, tmp_path: pathlib.Path) -> None:
        zip_path = tmp_path / constants.ARCHIVE_FILE_NAME
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("../escape.txt", b"x")
        zip_path.write_bytes(buffer.getvalue())
        with pytest.raises(errors.MobileUiInstallError):
            mobile_ui.extract_bundle_zip(zip_path, tmp_path)

    def test_rejects_bundle_zip_member(self, tmp_path: pathlib.Path) -> None:
        zip_path = tmp_path / constants.ARCHIVE_FILE_NAME
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(constants.ARCHIVE_FILE_NAME, b"x")
            archive.writestr("index.html", b"<html/>")
        zip_path.write_bytes(buffer.getvalue())
        with pytest.raises(errors.MobileUiInstallError):
            mobile_ui.extract_bundle_zip(zip_path, tmp_path)

    def test_rejects_encrypted_member(self, tmp_path: pathlib.Path) -> None:
        tree = {"index.html": b"<html/>"}
        zip_path = tmp_path / constants.ARCHIVE_FILE_NAME
        zip_path.write_bytes(test_server.build_bundle_zip(tree))
        original_infolist = zipfile.ZipFile.infolist

        def infolist_with_encryption(self):
            infos = original_infolist(self)
            if infos:
                infos[0].flag_bits = 0x1
            return infos

        with mock.patch.object(zipfile.ZipFile, "infolist", infolist_with_encryption):
            with pytest.raises(errors.MobileUiInstallError, match="encrypted"):
                mobile_ui.extract_bundle_zip(zip_path, tmp_path)

    def test_rejects_too_many_members(self, tmp_path: pathlib.Path) -> None:
        zip_path = tmp_path / constants.ARCHIVE_FILE_NAME
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("index.html", b"<html/>")
            archive.writestr("extra.txt", b"x")
        zip_path.write_bytes(buffer.getvalue())
        with mock.patch.object(constants, "MAX_FILES", 1):
            with pytest.raises(errors.MobileUiInstallError, match="too many files"):
                archive_module.extract_bundle_zip(zip_path, tmp_path)

    def test_rejects_uncompressed_size_over_cap(self, tmp_path: pathlib.Path) -> None:
        tree = {"index.html": b"<html>0123456789</html>"}
        zip_bytes = test_server.build_bundle_zip(tree)
        zip_path = tmp_path / constants.ARCHIVE_FILE_NAME
        zip_path.write_bytes(zip_bytes)
        with mock.patch.object(constants, "MAX_TOTAL_BYTES", 5):
            with pytest.raises(errors.MobileUiInstallError, match="uncompressed size exceeds cap"):
                archive_module.extract_bundle_zip(zip_path, tmp_path)