#  This file is part of OctoBot (https://github.com/Drakkar-Software/OctoBot)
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

import _pytest.outcomes
import pytest

import ccxt
import octobot_trading.errors as trading_errors
import tests.test_utils.live_request_timeout_test_util as live_request_timeout_test_util


_SAMPLE_MARKERS = ("example_exchange", "api.example.com")

_DEXSCREENER_URL_TIMEOUT = (
    "ob_dexscreener GET https://api.dexscreener.com/tokens/v1/bsc/0x7130"
)


class TestIsRequestTimeoutFor:
    def test_returns_true_for_request_timeout_with_matching_marker(self) -> None:
        exc = ccxt.RequestTimeout(_DEXSCREENER_URL_TIMEOUT)
        assert live_request_timeout_test_util.is_request_timeout_for(
            exc,
            markers=_SAMPLE_MARKERS + ("ob_dexscreener",),
        )

    def test_returns_false_when_marker_does_not_match(self) -> None:
        exc = ccxt.RequestTimeout("bingx GET https://open-api.bingx.com/...")
        assert not live_request_timeout_test_util.is_request_timeout_for(
            exc,
            markers=("ob_dexscreener", "api.dexscreener.com"),
        )

    def test_raises_when_markers_empty(self) -> None:
        exc = ccxt.RequestTimeout(_DEXSCREENER_URL_TIMEOUT)
        with pytest.raises(ValueError, match="non-empty"):
            live_request_timeout_test_util.is_request_timeout_for(exc, markers=())

    def test_returns_true_for_network_error_wrapping_request_timeout_cause(self) -> None:
        cause = ccxt.RequestTimeout(_DEXSCREENER_URL_TIMEOUT)
        exc = trading_errors.NetworkError(
            f"Request network error (RequestTimeout): {_DEXSCREENER_URL_TIMEOUT}"
        )
        exc.__cause__ = cause
        assert live_request_timeout_test_util.is_request_timeout_for(
            exc,
            markers=("api.dexscreener.com",),
        )

    def test_returns_false_for_unrelated_value_error(self) -> None:
        assert not live_request_timeout_test_util.is_request_timeout_for(
            ValueError("api.example.com timed out"),
            markers=_SAMPLE_MARKERS,
        )

    def test_returns_false_when_timeout_only_on_context_not_cause(self) -> None:
        context_timeout = ccxt.RequestTimeout(_DEXSCREENER_URL_TIMEOUT)
        outer = ValueError("wrapper without cause chain")
        outer.__context__ = context_timeout
        assert not live_request_timeout_test_util.is_request_timeout_for(
            outer,
            markers=("api.dexscreener.com",),
        )

    def test_returns_false_for_network_error_without_request_timeout_token(self) -> None:
        exc = trading_errors.NetworkError(
            "Request network error (ExchangeNotAvailable): bingx unavailable"
        )
        assert not live_request_timeout_test_util.is_request_timeout_for(
            exc,
            markers=_SAMPLE_MARKERS,
        )


class TestCallSkippingRequestTimeout:
    def test_returns_operation_result_on_success(self) -> None:
        result = live_request_timeout_test_util.call_skipping_request_timeout(
            lambda: 42,
            markers=_SAMPLE_MARKERS,
            skip_label="Example",
        )
        assert result == 42

    def test_skips_when_matching_request_timeout(self) -> None:
        def raise_timeout() -> None:
            raise ccxt.RequestTimeout(
                f"example_exchange GET https://{_SAMPLE_MARKERS[1]}/path"
            )

        with pytest.raises(_pytest.outcomes.Skipped) as skip_info:
            live_request_timeout_test_util.call_skipping_request_timeout(
                raise_timeout,
                markers=_SAMPLE_MARKERS,
                skip_label="Example",
            )
        skip_reason = skip_info.value.msg
        assert skip_reason is not None
        assert "Example unavailable:" in skip_reason

    def test_propagates_non_matching_exception(self) -> None:
        def raise_bingx_timeout() -> None:
            raise ccxt.RequestTimeout("bingx GET https://open-api.bingx.com/")

        with pytest.raises(ccxt.RequestTimeout):
            live_request_timeout_test_util.call_skipping_request_timeout(
                raise_bingx_timeout,
                markers=("ob_dexscreener",),
                skip_label="DexScreener",
            )


class TestAsyncCallSkippingRequestTimeout:
    @pytest.mark.asyncio
    async def test_returns_operation_result_on_success(self) -> None:
        async def async_success() -> str:
            return "ok"

        result = await live_request_timeout_test_util.async_call_skipping_request_timeout(
            async_success,
            markers=_SAMPLE_MARKERS,
            skip_label="Example",
        )
        assert result == "ok"

    @pytest.mark.asyncio
    async def test_skips_when_matching_request_timeout(self) -> None:
        async def async_raise_timeout() -> None:
            raise ccxt.RequestTimeout(
                f"example_exchange GET https://{_SAMPLE_MARKERS[1]}/async"
            )

        with pytest.raises(_pytest.outcomes.Skipped) as skip_info:
            await live_request_timeout_test_util.async_call_skipping_request_timeout(
                async_raise_timeout,
                markers=_SAMPLE_MARKERS,
                skip_label="Example",
            )
        skip_reason = skip_info.value.msg
        assert skip_reason is not None
        assert "Example unavailable:" in skip_reason

    @pytest.mark.asyncio
    async def test_propagates_non_matching_exception(self) -> None:
        async def async_raise_other() -> None:
            raise ValueError("not a timeout")

        with pytest.raises(ValueError, match="not a timeout"):
            await live_request_timeout_test_util.async_call_skipping_request_timeout(
                async_raise_other,
                markers=_SAMPLE_MARKERS,
                skip_label="Example",
            )