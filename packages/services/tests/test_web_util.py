#  Drakkar-Software OctoBot-Services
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

import octobot_commons.logging as octobot_commons_logging

import octobot_services.interfaces.util.web as web_module
from octobot_services.interfaces.util.web import open_in_background_browser
from octobot_services.interfaces.util.web import schedule_open_in_background_browser


class TestOpenInBackgroundBrowser:
    def test_open_in_background_browser_is_importable_from_octobot_services(self):
        assert callable(open_in_background_browser)

    def test_open_in_background_browser_calls_webbrowser_open(self):
        with mock.patch("octobot_services.interfaces.util.web.webbrowser.open") as webbrowser_open_mock:
            open_in_background_browser("http://localhost:8000/app")
        webbrowser_open_mock.assert_called_once_with("http://localhost:8000/app")


class TestScheduleOpenInBackgroundBrowser:
    def test_starts_daemon_thread_named_open_in_background_browser(self):
        test_logger = octobot_commons_logging.get_logger("test_schedule_open")
        with mock.patch("octobot_services.interfaces.util.web.threading.Thread") as thread_class_mock:
            thread_instance = mock.Mock()
            thread_class_mock.return_value = thread_instance
            schedule_open_in_background_browser("http://127.0.0.1:8000/app", test_logger)
        thread_class_mock.assert_called_once()
        _, kwargs = thread_class_mock.call_args
        assert kwargs["daemon"] is True
        assert kwargs["name"] == "OpenInBackgroundBrowser"
        thread_instance.start.assert_called_once()

    def test_thread_target_calls_open_in_background_browser(self):
        test_logger = octobot_commons_logging.get_logger("test_schedule_open_target")
        with mock.patch.object(web_module, "open_in_background_browser") as open_mock:
            with mock.patch("octobot_services.interfaces.util.web.threading.Thread") as thread_class_mock:
                captured = {}

                def capture_thread(**kwargs):
                    captured["target"] = kwargs["target"]
                    return mock.Mock()

                thread_class_mock.side_effect = capture_thread
                schedule_open_in_background_browser("http://127.0.0.1:8000/app", test_logger)
                captured["target"]()
        open_mock.assert_called_once_with("http://127.0.0.1:8000/app")
