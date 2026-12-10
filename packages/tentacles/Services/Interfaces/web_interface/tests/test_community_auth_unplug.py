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
import aiohttp
import octobot.enums
import octobot_commons.authentication as authentication

import tentacles.Services.Interfaces.web_interface.tests as web_interface_tests


_LOCAL_HOST = "http://localhost:"
_CLOUD_STRATEGIES_STUB = []
_NODE_ADMIN_URL_STUB = "http://node.test/app"


def _page_url(port: int, path: str) -> str:
    return f"{_LOCAL_HOST}{port}{path}"


@pytest.mark.asyncio
class TestCommunityRegisterRouteAbsent:
    async def test_community_register_not_in_url_map(self):
        async with web_interface_tests.get_web_interface(
            False, octobot.enums.OctoBotDistribution.DEFAULT
        ) as web_interface_instance:
            registered_rules = {
                rule.rule for rule in web_interface_instance.server_instance.url_map.iter_rules()
            }
            assert "/community_register" not in registered_rules


@pytest.mark.asyncio
class TestPublicCommunityPage:
    async def test_anonymous_community_has_soft_login_without_login_form(self):
        with mock.patch(
            "tentacles.Services.Interfaces.web_interface.models.get_cloud_strategies",
            mock.Mock(return_value=_CLOUD_STRATEGIES_STUB),
        ), mock.patch(
            "tentacles.Services.Interfaces.web_interface.models.build_node_web_ui_url",
            mock.Mock(return_value=_NODE_ADMIN_URL_STUB),
        ):
            async with web_interface_tests.get_web_interface(
                False, octobot.enums.OctoBotDistribution.DEFAULT
            ) as web_interface_instance:
                community_url = _page_url(web_interface_instance.port, "/community")
                async with aiohttp.ClientSession() as session:
                    async with web_interface_tests._aihttp_request(session, community_url) as response:
                        assert response.status == 200
                        body = await response.text()
                assert "input type=submit value=Login" not in body
                assert "Logged in as" not in body
                assert "next=%2Fextensions" in body or "next=/extensions" in body
                assert "next=extensions" not in body
                assert "View the " not in body
                assert "Strategies" in body
                assert "customization and backtesting" in body
                assert "OctoBot browser app" in body
                assert f'href="{_NODE_ADMIN_URL_STUB}">OctoBot node</a>' in body
                assert "cloud_dark.png" not in body
                assert "octobot-cloud.png" not in body
                assert "www.octobot.cloud/explore" not in body
                assert "OctoBot cloud strategies" not in body
                assert "community-bot-stats" not in body
                assert "already installed OctoBots" not in body

    async def test_anonymous_navbar_has_no_strategy_design_link(self):
        async with web_interface_tests.get_web_interface(
            False, octobot.enums.OctoBotDistribution.DEFAULT
        ) as web_interface_instance:
            community_url = _page_url(web_interface_instance.port, "/community")
            async with aiohttp.ClientSession() as session:
                async with web_interface_tests._aihttp_request(session, community_url) as response:
                    body = await response.text()
            assert 'href="/extensions"><i class="fa-solid fa-lock"></i> Strategy design' not in body


@pytest.mark.asyncio
class TestCommunityLoginPage:
    async def test_community_login_has_no_signup_link(self):
        async with web_interface_tests.get_web_interface(
            False, octobot.enums.OctoBotDistribution.DEFAULT
        ) as web_interface_instance:
            login_url = _page_url(web_interface_instance.port, "/community_login")
            async with aiohttp.ClientSession() as session:
                async with web_interface_tests._aihttp_request(session, login_url) as response:
                    body = await response.text()
            assert "community_register" not in body
            assert "Create your account" not in body
            assert "community-bot-stats" not in body
            assert "already installed OctoBots" not in body


@pytest.mark.asyncio
class TestExtensionsDeepLinkLogin:
    async def test_unauthenticated_extensions_offers_community_login(self):
        async with web_interface_tests.get_web_interface(
            False, octobot.enums.OctoBotDistribution.DEFAULT
        ) as web_interface_instance:
            extensions_url = _page_url(web_interface_instance.port, "/extensions")
            async with aiohttp.ClientSession() as session:
                async with web_interface_tests._aihttp_request(session, extensions_url) as response:
                    body = await response.text()
            assert "community_login" in body
            assert "next=%2Fextensions" in body or "next=/extensions" in body


@pytest.mark.asyncio
class TestSafeNextRedirects:
    async def test_tradingview_login_cta_uses_path_safe_next(self):
        async with web_interface_tests.get_web_interface(
            False, octobot.enums.OctoBotDistribution.DEFAULT
        ) as web_interface_instance:
            page_url = _page_url(web_interface_instance.port, "/tradingview_email_config")
            async with aiohttp.ClientSession() as session:
                async with web_interface_tests._aihttp_request(session, page_url) as response:
                    body = await response.text()
            assert "next=%2Ftradingview_email_config" in body or "next=/tradingview_email_config" in body
            assert "next=tradingview_email_config" not in body

    async def test_authenticated_community_logout_uses_path_safe_next(self):
        with mock.patch(
            "tentacles.Services.Interfaces.web_interface.models.get_cloud_strategies",
            mock.Mock(return_value=_CLOUD_STRATEGIES_STUB),
        ):
            async with web_interface_tests.get_web_interface(
                False, octobot.enums.OctoBotDistribution.DEFAULT
            ) as web_interface_instance:
                authenticator = authentication.Authenticator.instance()
                with mock.patch.object(authenticator, "is_logged_in", return_value=True), mock.patch.object(
                    authenticator, "get_logged_in_email", return_value="user@test.com"
                ):
                    page_url = _page_url(web_interface_instance.port, "/community")
                    async with aiohttp.ClientSession() as session:
                        async with web_interface_tests._aihttp_request(session, page_url) as response:
                            body = await response.text()
            assert "next=%2Fcommunity" in body or "next=/community" in body
            assert "next=community" not in body


@pytest.mark.asyncio
class TestStrategyDesignNavbarGate:
    async def test_strategy_design_nav_shown_when_authenticated_without_package(self):
        with mock.patch(
            "tentacles.Services.Interfaces.web_interface.models.get_cloud_strategies",
            mock.Mock(return_value=_CLOUD_STRATEGIES_STUB),
        ):
            async with web_interface_tests.get_web_interface(
                False, octobot.enums.OctoBotDistribution.DEFAULT
            ) as web_interface_instance:
                authenticator = authentication.Authenticator.instance()
                with mock.patch.object(authenticator, "is_logged_in", return_value=True), mock.patch.object(
                    authenticator, "has_open_source_package", return_value=False
                ):
                    page_url = _page_url(web_interface_instance.port, "/community")
                    async with aiohttp.ClientSession() as session:
                        async with web_interface_tests._aihttp_request(session, page_url) as response:
                            body = await response.text()
                assert 'href="/extensions"><i class="fa-solid fa-lock"></i> Strategy design' in body

    async def test_strategy_design_nav_hidden_when_package_present(self):
        with mock.patch(
            "tentacles.Services.Interfaces.web_interface.models.get_cloud_strategies",
            mock.Mock(return_value=_CLOUD_STRATEGIES_STUB),
        ):
            async with web_interface_tests.get_web_interface(
                False, octobot.enums.OctoBotDistribution.DEFAULT
            ) as web_interface_instance:
                authenticator = authentication.Authenticator.instance()
                with mock.patch.object(authenticator, "is_logged_in", return_value=True), mock.patch.object(
                    authenticator, "has_open_source_package", return_value=True
                ):
                    page_url = _page_url(web_interface_instance.port, "/community")
                    async with aiohttp.ClientSession() as session:
                        async with web_interface_tests._aihttp_request(session, page_url) as response:
                            body = await response.text()
                assert 'href="/extensions"><i class="fa-solid fa-lock"></i> Strategy design' not in body