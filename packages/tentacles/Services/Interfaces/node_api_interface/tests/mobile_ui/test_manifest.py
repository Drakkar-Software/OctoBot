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
import tentacles.Services.Interfaces.node_api_interface.mobile_ui.errors as errors

from . import mobile_ui_test_server as test_server

DEFAULT_SEQUENCE = test_server.DEFAULT_TEST_SEQUENCE


def _valid_files():
    return [
        {"path": "index.html", "sha256": "a" * 64, "size": 10},
    ]


def _base_raw(version: str = "abcd1234", sequence: int = DEFAULT_SEQUENCE) -> dict:
    return {
        "schema": constants.MANIFEST_SCHEMA,
        "sequence": sequence,
        "version": version,
        "files": _valid_files(),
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
        version = "abcd1234"
        raw = _base_raw(version)
        manifest = mobile_ui.parse_and_validate(raw)
        assert manifest["version"] == version
        assert manifest["sequence"] == DEFAULT_SEQUENCE

    def test_ignores_extra_signature_field(self):
        raw = _base_raw()
        raw["signature"] = "legacy-base64-signature"
        manifest = mobile_ui.parse_and_validate(raw)
        assert "signature" not in manifest

    def test_wrong_schema(self):
        raw = _base_raw()
        raw["schema"] = 1
        with pytest.raises(errors.ManifestInvalidError):
            mobile_ui.parse_and_validate(raw)

    def test_bad_version(self):
        raw = _base_raw("NOT_HEX")
        with pytest.raises(errors.ManifestInvalidError):
            mobile_ui.parse_and_validate(raw)

    def test_missing_index_html(self):
        raw = _base_raw()
        raw["files"] = [{"path": "other.html", "sha256": "a" * 64, "size": 1}]
        with pytest.raises(errors.ManifestInvalidError):
            mobile_ui.parse_and_validate(raw)

    def test_duplicate_paths(self):
        raw = _base_raw()
        raw["files"] = [
            {"path": "index.html", "sha256": "a" * 64, "size": 1},
            {"path": "Index.html", "sha256": "b" * 64, "size": 1},
        ]
        with pytest.raises(errors.ManifestInvalidError):
            mobile_ui.parse_and_validate(raw)

    def test_bad_sha256(self):
        raw = _base_raw()
        raw["files"] = [{"path": "index.html", "sha256": "ZZ" * 32, "size": 1}]
        with pytest.raises(errors.ManifestInvalidError):
            mobile_ui.parse_and_validate(raw)

    def test_over_max_files(self):
        files = [
            {"path": f"file{i}.txt", "sha256": "a" * 64, "size": 0}
            for i in range(constants.MAX_FILES)
        ]
        files.append({"path": "index.html", "sha256": "b" * 64, "size": 0})
        raw = _base_raw()
        raw["files"] = files
        with pytest.raises(errors.ManifestInvalidError):
            mobile_ui.parse_and_validate(raw)

    def test_over_total_bytes(self):
        raw = _base_raw()
        raw["files"] = [
            {
                "path": "index.html",
                "sha256": "a" * 64,
                "size": constants.MAX_TOTAL_BYTES + 1,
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
            del raw["sequence"]
        else:
            raw["sequence"] = sequence_value
        with pytest.raises(Exception) as exc_info:
            mobile_ui.parse_and_validate(raw)
        assert exc_info.value.code == "manifest_invalid"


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