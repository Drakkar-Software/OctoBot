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

import pytest

import tentacles.Services.Interfaces.node_api_interface.mobile_ui as mobile_ui
import tentacles.Services.Interfaces.node_api_interface.mobile_ui.constants as constants
import tentacles.Services.Interfaces.node_api_interface.mobile_ui.enums as enums
import tentacles.Services.Interfaces.node_api_interface.mobile_ui.errors as errors

from . import mobile_ui_test_server as test_server

DEFAULT_SEQUENCE = test_server.DEFAULT_TEST_SEQUENCE
_FIELD = enums.MobileUiJsonField


def _valid_files():
    return [
        {
            _FIELD.PATH: constants.ARCHIVE_FILE_NAME,
            _FIELD.SHA256: "a" * 64,
            _FIELD.SIZE: 100,
        },
    ]


def _base_raw(version: str = "abcd1234", sequence: int = DEFAULT_SEQUENCE) -> dict:
    return {
        _FIELD.SCHEMA: constants.MANIFEST_SCHEMA,
        _FIELD.SEQUENCE: sequence,
        _FIELD.VERSION: version,
        _FIELD.FILES: _valid_files(),
    }


class TestValidateRelativePath:
    @pytest.mark.parametrize(
        "path",
        [
            "",
            "/index.html",
            "foo" + chr(92) + "bar",
            "foo:bar",
            "a/../b",
            "a/./b",
            "a//b",
        ],
    )
    def test_rejects_invalid_paths(self, path):
        with pytest.raises(errors.ManifestInvalidError):
            mobile_ui.validate_relative_path(path)

    def test_accepts_posix_relative(self):
        mobile_ui.validate_relative_path("_expo/static/js/web/entry-abc.js")


class TestParseAndValidate:
    def test_valid_manifest(self):
        version = "abcd1234abcd1234"
        raw = _base_raw(version)
        manifest = mobile_ui.parse_and_validate(raw)
        assert manifest[_FIELD.VERSION] == version
        assert manifest[_FIELD.SEQUENCE] == DEFAULT_SEQUENCE

    def test_ignores_extra_signature_field(self):
        raw = _base_raw()
        raw["signature"] = "legacy-base64-signature"
        manifest = mobile_ui.parse_and_validate(raw)
        assert "signature" not in manifest

    def test_wrong_schema(self):
        raw = _base_raw()
        raw[_FIELD.SCHEMA] = 1
        with pytest.raises(errors.ManifestInvalidError):
            mobile_ui.parse_and_validate(raw)

    def test_schema2_rejected(self):
        raw = _base_raw()
        raw[_FIELD.SCHEMA] = 2
        with pytest.raises(errors.ManifestInvalidError):
            mobile_ui.parse_and_validate(raw)

    def test_bad_version(self):
        raw = _base_raw("NOT_HEX")
        with pytest.raises(errors.ManifestInvalidError):
            mobile_ui.parse_and_validate(raw)

    def test_wrong_files_length(self):
        raw = _base_raw()
        raw[_FIELD.FILES] = [
            {_FIELD.PATH: constants.ARCHIVE_FILE_NAME, _FIELD.SHA256: "a" * 64, _FIELD.SIZE: 1},
            {_FIELD.PATH: "other.zip", _FIELD.SHA256: "b" * 64, _FIELD.SIZE: 1},
        ]
        with pytest.raises(errors.ManifestInvalidError):
            mobile_ui.parse_and_validate(raw)

    def test_wrong_archive_name(self):
        raw = _base_raw()
        raw[_FIELD.FILES] = [{_FIELD.PATH: "other.zip", _FIELD.SHA256: "a" * 64, _FIELD.SIZE: 1}]
        with pytest.raises(errors.ManifestInvalidError):
            mobile_ui.parse_and_validate(raw)

    def test_bad_sha256(self):
        raw = _base_raw()
        raw[_FIELD.FILES] = [
            {_FIELD.PATH: constants.ARCHIVE_FILE_NAME, _FIELD.SHA256: "ZZ" * 32, _FIELD.SIZE: 1},
        ]
        with pytest.raises(errors.ManifestInvalidError):
            mobile_ui.parse_and_validate(raw)

    def test_over_total_bytes(self):
        raw = _base_raw()
        raw[_FIELD.FILES] = [
            {
                _FIELD.PATH: constants.ARCHIVE_FILE_NAME,
                _FIELD.SHA256: "a" * 64,
                _FIELD.SIZE: constants.MAX_TOTAL_BYTES + 1,
            },
        ]
        with pytest.raises(errors.ManifestInvalidError):
            mobile_ui.parse_and_validate(raw)

    @pytest.mark.parametrize(
        "sequence_value",
        [None, 0, -1, True, 1.5, "100", constants.MAX_SEQUENCE + 1],
        ids=[
            "missing",
            "zero",
            "negative",
            "bool",
            "float",
            "string",
            "above_max",
        ],
    )
    def test_invalid_sequence_rejected(self, sequence_value):
        raw = _base_raw()
        if sequence_value is None:
            del raw[_FIELD.SEQUENCE]
        else:
            raw[_FIELD.SEQUENCE] = sequence_value
        with pytest.raises(Exception) as exc_info:
            mobile_ui.parse_and_validate(raw)
        assert exc_info.value.code == "manifest_invalid"


class TestPeekInstalledIdentity:
    def test_returns_sequence_and_version(self):
        identity = mobile_ui.peek_installed_identity(
            {
                _FIELD.SCHEMA: 2,
                _FIELD.SEQUENCE: 42,
                _FIELD.VERSION: "abcd1234abcd1234",
                _FIELD.FILES: [],
            }
        )
        assert identity == {_FIELD.SEQUENCE: 42, _FIELD.VERSION: "abcd1234abcd1234"}

    def test_invalid_returns_none(self):
        assert mobile_ui.peek_installed_identity({_FIELD.SCHEMA: 1}) is None


class TestIsAllowedUpdateBaseUrl:
    @pytest.mark.parametrize(
        "url",
        [
            "https://new.mobile.octobot.cloud/embed",
            "https://example.com",
        ],
    )
    def test_https_allowed(self, url):
        assert mobile_ui.is_allowed_update_base_url(url) is True

    @pytest.mark.parametrize(
        "url",
        [
            "http://127.0.0.1:8787",
            "http://localhost:8787",
            "http://[::1]:8787",
        ],
    )
    def test_loopback_http_allowed(self, url):
        assert mobile_ui.is_allowed_update_base_url(url) is True

    @pytest.mark.parametrize(
        "url",
        [
            "",
            "http://evil.example/embed",
            "ftp://127.0.0.1",
            "not-a-url",
        ],
    )
    def test_disallowed_urls(self, url):
        assert mobile_ui.is_allowed_update_base_url(url) is False