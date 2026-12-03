#  Drakkar-Software OctoBot-Interfaces
#  Copyright (c) Drakkar-Software, All rights reserved.
#
#  This library is free software; you can redistribute it and/or
#  modify it under the terms of the GNU Lesser General Public
#  License as published by the Free Software Foundation; either
#  version 3.0 of the License, or (at your option) any later version.
#
#  This library is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
#  Lesser General Public License for more details.
#
#  You should have received a copy of the GNU Lesser General Public
#  License along with this library.

import pathlib

import mock
import pytest
from fastapi.testclient import TestClient

import octobot_services.constants as services_constants
import tentacles.Services.Interfaces.node_api_interface.node_api as node_api_module
import tentacles.Services.Interfaces.node_api_interface.utils as node_api_utils


class TestShouldOpenNodeUiInBrowser:
    def test_defaults_to_true_when_config_key_missing(self):
        interface = node_api_module.NodeApiInterface({})
        assert interface._should_open_node_ui_in_browser() is True

    def test_returns_false_when_config_disables_auto_open(self):
        interface = node_api_module.NodeApiInterface({
            services_constants.CONFIG_CATEGORY_SERVICES: {
                services_constants.CONFIG_NODE_API: {
                    services_constants.CONFIG_AUTO_OPEN_IN_WEB_BROWSER: False,
                }
            }
        })
        assert interface._should_open_node_ui_in_browser() is False


class TestOpenNodeUiOnBrowser:
    def test_open_node_ui_on_browser_schedules_app_path(self):
        interface = node_api_module.NodeApiInterface({})
        interface.logger = mock.Mock()
        interface.port = 8000
        with mock.patch(
            "tentacles.Services.Interfaces.node_api_interface.node_api.web_util.schedule_open_in_background_browser"
        ) as schedule_mock:
            interface._open_node_ui_on_browser()
        schedule_mock.assert_called_once_with(
            "http://127.0.0.1:8000/app",
            interface.logger,
        )


class TestRootRedirectsToApp:
    def test_root_redirects_to_app(self):
        if node_api_utils.get_dist_directory() is None:
            pytest.skip("no frontend build available")
        client = TestClient(node_api_module.NodeApiInterface.create_app())
        response = client.get("/", follow_redirects=False)
        assert response.status_code == 307
        assert response.headers["location"] == "/app"


class TestNodeApiLifespanSchedulesBrowserOpen:
    def test_lifespan_schedules_open_when_node_ui_open_url_set(self):
        if node_api_utils.get_dist_directory() is None:
            pytest.skip("no frontend build available")
        with mock.patch(
            "tentacles.Services.Interfaces.node_api_interface.node_api.web_util.schedule_open_in_background_browser"
        ) as schedule_mock:
            app = node_api_module.NodeApiInterface.create_app(
                node_ui_open_url="http://127.0.0.1:8000/app",
            )
            with TestClient(app):
                pass
        schedule_mock.assert_called_once_with(
            "http://127.0.0.1:8000/app",
            mock.ANY,
        )

    def test_lifespan_skips_schedule_when_node_ui_open_url_unset(self):
        if node_api_utils.get_dist_directory() is None:
            pytest.skip("no frontend build available")
        with mock.patch(
            "tentacles.Services.Interfaces.node_api_interface.node_api.web_util.schedule_open_in_background_browser"
        ) as schedule_mock:
            app = node_api_module.NodeApiInterface.create_app(node_ui_open_url=None)
            with TestClient(app):
                pass
        schedule_mock.assert_not_called()


@pytest.mark.asyncio
class TestNodeApiInterfaceAutoOpenOnStart:
    async def test_async_run_passes_node_ui_open_url_when_enabled_and_dist_exists(self):
        interface = node_api_module.NodeApiInterface({})
        interface.logger = mock.Mock()
        interface.node_api_service = mock.Mock()
        interface.node_api_service.get_bind_host.return_value = "0.0.0.0"
        interface.node_api_service.get_bind_port.return_value = 8000
        interface.node_api_service.get_node_sqlite_file.return_value = None
        interface.node_api_service.get_node_postgres_url.return_value = None
        interface.node_api_service.get_node_external_host.return_value = None
        interface.node_api_service.get_backend_cors_origins.return_value = ""
        interface.node_api_service.get_backend_cors_origin_regex.return_value = ""
        interface.server = mock.Mock()
        interface.server.serve = mock.AsyncMock()
        dist_path = pathlib.Path("/tmp/node-ui-dist")
        create_app_mock = mock.Mock(return_value=mock.Mock())
        with mock.patch(
            "tentacles.Services.Interfaces.node_api_interface.node_api.scheduler.is_initialized",
            return_value=True,
        ), mock.patch.object(
            node_api_module.NodeApiInterface,
            "create_app",
            create_app_mock,
        ), mock.patch(
            "tentacles.Services.Interfaces.node_api_interface.node_api.get_dist_directory",
            return_value=dist_path,
        ), mock.patch.object(
            interface,
            "_open_node_ui_on_browser",
            mock.Mock(),
        ) as open_browser_mock, mock.patch(
            "tentacles.Services.Interfaces.node_api_interface.node_api.uvicorn.Config",
        ), mock.patch(
            "tentacles.Services.Interfaces.node_api_interface.node_api.uvicorn.Server",
        ) as server_class_mock:
            server_class_mock.return_value = interface.server
            await interface._async_run()
        create_app_mock.assert_called_once_with(
            external_host=None,
            node_ui_open_url="http://127.0.0.1:8000/app",
        )
        open_browser_mock.assert_not_called()

    async def test_async_run_passes_node_ui_open_url_none_when_auto_open_disabled(self):
        interface = node_api_module.NodeApiInterface({
            services_constants.CONFIG_CATEGORY_SERVICES: {
                services_constants.CONFIG_NODE_API: {
                    services_constants.CONFIG_AUTO_OPEN_IN_WEB_BROWSER: False,
                }
            }
        })
        interface.logger = mock.Mock()
        interface.node_api_service = mock.Mock()
        interface.node_api_service.get_bind_host.return_value = "0.0.0.0"
        interface.node_api_service.get_bind_port.return_value = 8000
        interface.node_api_service.get_node_sqlite_file.return_value = None
        interface.node_api_service.get_node_postgres_url.return_value = None
        interface.node_api_service.get_node_external_host.return_value = None
        interface.node_api_service.get_backend_cors_origins.return_value = ""
        interface.node_api_service.get_backend_cors_origin_regex.return_value = ""
        interface.server = mock.Mock()
        interface.server.serve = mock.AsyncMock()
        create_app_mock = mock.Mock(return_value=mock.Mock())
        with mock.patch(
            "tentacles.Services.Interfaces.node_api_interface.node_api.scheduler.is_initialized",
            return_value=True,
        ), mock.patch.object(
            node_api_module.NodeApiInterface,
            "create_app",
            create_app_mock,
        ), mock.patch(
            "tentacles.Services.Interfaces.node_api_interface.node_api.get_dist_directory",
            return_value=pathlib.Path("/tmp/node-ui-dist"),
        ), mock.patch.object(
            interface,
            "_open_node_ui_on_browser",
            mock.Mock(),
        ) as open_browser_mock, mock.patch(
            "tentacles.Services.Interfaces.node_api_interface.node_api.uvicorn.Config",
        ), mock.patch(
            "tentacles.Services.Interfaces.node_api_interface.node_api.uvicorn.Server",
        ) as server_class_mock:
            server_class_mock.return_value = interface.server
            await interface._async_run()
        create_app_mock.assert_called_once_with(
            external_host=None,
            node_ui_open_url=None,
        )
        open_browser_mock.assert_not_called()