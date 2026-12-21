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

import mock
import pytest

import tentacles.Services.Interfaces.web_interface.web as web_interface_module


@pytest.mark.asyncio
class TestWebInterfaceSchedulesBrowserOpenOnStart:
    async def test_async_run_schedules_browser_when_should_open_is_true(self):
        with mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.interfaces_util.get_bot_api",
            return_value=None,
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.octobot_tentacles_manager.api.get_tentacle_config",
            return_value={},
        ):
            interface = web_interface_module.WebInterface({})
        interface.logger = mock.Mock()
        interface.host = "127.0.0.1"
        interface.port = 5001
        interface.should_open_web_interface = True
        interface.uvicorn_server = mock.Mock()
        interface.uvicorn_server.serve = mock.AsyncMock()
        with mock.patch.object(interface, "is_bot_ready", return_value=True), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.interfaces_util.get_edited_config",
            return_value={},
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.configuration_manager.get_distribution",
            return_value=mock.Mock(),
        ), mock.patch.object(interface, "_register_routes"), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.web_interface_root.update_registered_plugins"
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.web_interface_plugins.register_all_plugins",
            return_value=[],
        ), mock.patch.object(interface, "init_flask_plugins_and_config"), mock.patch.object(
            interface, "_prepare_websocket"
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.websockets.build_composite_asgi_app",
            return_value=mock.Mock(),
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.uvicorn.Config",
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.uvicorn.Server",
        ) as server_class_mock, mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.uvicorn_log_util.apply_minimal_uvicorn_logging"
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.uvicorn_log_util.minimal_uvicorn_config_kwargs",
            return_value={},
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.Service_bases.WebService.instance"
        ) as web_service_mock, mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.web_util.schedule_open_in_background_browser"
        ) as schedule_mock, mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.web_util.open_in_background_browser"
        ) as sync_open_mock:
            web_service_mock.return_value.get_web_server_url.return_value = "127.0.0.1:5001"
            server_class_mock.return_value = interface.uvicorn_server
            await interface._async_run()
        schedule_mock.assert_called_once_with("http://127.0.0.1:5001", interface.logger)
        sync_open_mock.assert_not_called()

    async def test_async_run_skips_schedule_when_should_open_is_false(self):
        with mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.interfaces_util.get_bot_api",
            return_value=None,
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.octobot_tentacles_manager.api.get_tentacle_config",
            return_value={},
        ):
            interface = web_interface_module.WebInterface({})
        interface.logger = mock.Mock()
        interface.host = "127.0.0.1"
        interface.port = 5001
        interface.should_open_web_interface = False
        interface.uvicorn_server = mock.Mock()
        interface.uvicorn_server.serve = mock.AsyncMock()
        with mock.patch.object(interface, "is_bot_ready", return_value=True), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.interfaces_util.get_edited_config",
            return_value={},
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.configuration_manager.get_distribution",
            return_value=mock.Mock(),
        ), mock.patch.object(interface, "_register_routes"), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.web_interface_root.update_registered_plugins"
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.web_interface_plugins.register_all_plugins",
            return_value=[],
        ), mock.patch.object(interface, "init_flask_plugins_and_config"), mock.patch.object(
            interface, "_prepare_websocket"
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.websockets.build_composite_asgi_app",
            return_value=mock.Mock(),
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.uvicorn.Config",
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.uvicorn.Server",
        ) as server_class_mock, mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.uvicorn_log_util.apply_minimal_uvicorn_logging"
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.uvicorn_log_util.minimal_uvicorn_config_kwargs",
            return_value={},
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.Service_bases.WebService.instance"
        ) as web_service_mock, mock.patch(
            "tentacles.Services.Interfaces.web_interface.web.web_util.schedule_open_in_background_browser"
        ) as schedule_mock:
            web_service_mock.return_value.get_web_server_url.return_value = "127.0.0.1:5001"
            server_class_mock.return_value = interface.uvicorn_server
            await interface._async_run()
        schedule_mock.assert_not_called()