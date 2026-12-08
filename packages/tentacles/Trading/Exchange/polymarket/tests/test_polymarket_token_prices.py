#  Drakkar-Software OctoBot-Tentacles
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
import json
import unittest.mock as mock

import pytest

from tentacles.Trading.Exchange.polymarket.ccxt.polymarket_async import polymarket as PolymarketCCXT
from tentacles.Trading.Exchange.polymarket.ccxt.polymarket_sync import polymarket as PolymarketCCXTSync

_YES_TOKEN = "1001"
_NO_TOKEN = "1002"


def _gamma_market():
    # Gamma market whose YES token trades near 0.95: lastTradePrice, bestBid and bestAsk are market level
    return {
        "id": "500",
        "conditionId": "0xcondition",
        "question": "Synthetic question?",
        "slug": "synthetic-question",
        "active": True,
        "closed": False,
        "outcomes": json.dumps(["Yes", "No"]),
        "outcomePrices": json.dumps(["0.95", "0.05"]),
        "clobTokenIds": json.dumps([_YES_TOKEN, _NO_TOKEN]),
        "endDateIso": "2099-01-01",
        "lastTradePrice": 0.95,
        "bestBid": 0.94,
        "bestAsk": 0.96,
    }


def _outcome_market(exchange, outcome, token_id):
    # what fetch_markets builds: one market per outcome token, id = clobTokenId
    return exchange.parse_market(exchange.extend({}, _gamma_market(), {"optionType": outcome, "id": token_id}))


@pytest.mark.parametrize("client", [PolymarketCCXT, PolymarketCCXTSync])
def test_no_token_last_uses_its_own_quotes(client):
    exchange = client({})
    market = _outcome_market(exchange, "No", _NO_TOKEN)
    ticker = exchange.parse_ticker(exchange.extend({}, _gamma_market(), {"buyPrice": 0.04, "sellPrice": 0.06}), market)
    assert ticker["last"] == pytest.approx(0.05)
    assert ticker["close"] == pytest.approx(0.05)


@pytest.mark.parametrize("client", [PolymarketCCXT, PolymarketCCXTSync])
def test_no_token_without_quotes_uses_its_own_outcome_price_and_complement_quotes(client):
    exchange = client({})
    market = _outcome_market(exchange, "No", _NO_TOKEN)
    ticker = exchange.parse_ticker(_gamma_market(), market)
    assert ticker["last"] == pytest.approx(0.05)
    # Gamma bestBid/bestAsk(0.94/0.96) are the YES quotes: the NO token's are their complement
    assert ticker["bid"] == 0.04  # exact: no float noise from 1 - 0.96
    assert ticker["ask"] == 0.06


@pytest.mark.parametrize("client", [PolymarketCCXT, PolymarketCCXTSync])
def test_wide_spread_uses_outcome_price_not_quote_midpoint(client):
    exchange = client({})
    market = _outcome_market(exchange, "No", _NO_TOKEN)
    ticker = exchange.parse_ticker(exchange.extend({}, _gamma_market(), {"buyPrice": 0.01, "sellPrice": 0.99}), market)
    assert ticker["last"] == pytest.approx(0.05)
    assert ticker["bid"] == pytest.approx(0.01) and ticker["ask"] == pytest.approx(0.99)


@pytest.mark.parametrize("client", [PolymarketCCXT, PolymarketCCXTSync])
def test_second_token_of_multi_outcome_market_ignores_market_level_prices(client):
    exchange = client({})
    gamma = exchange.extend({}, _gamma_market(), {
        "outcomes": json.dumps(["A", "B", "C"]),
        "outcomePrices": json.dumps(["0.7", "0.2", "0.1"]),
        "clobTokenIds": json.dumps(["1", "2", "3"]),
    })
    market = exchange.parse_market(exchange.extend({}, gamma, {"optionType": "B", "id": "2"}))
    ticker = exchange.parse_ticker(gamma, market)
    assert ticker["last"] == pytest.approx(0.2)
    assert ticker["bid"] is None and ticker["ask"] is None


@pytest.mark.parametrize("client", [PolymarketCCXT, PolymarketCCXTSync])
def test_yes_token_unchanged(client):
    exchange = client({})
    market = _outcome_market(exchange, "Yes", _YES_TOKEN)
    assert exchange.parse_ticker(_gamma_market(), market)["last"] == pytest.approx(0.95)
    with_quotes = exchange.extend({}, _gamma_market(), {"buyPrice": 0.94, "sellPrice": 0.96})
    assert exchange.parse_ticker(with_quotes, market)["last"] == pytest.approx(0.95)
    # wide spread: the token's Gamma outcome price from the ticker(the Polymarket UI price) wins
    wide = exchange.extend({}, _gamma_market(), {
        "buyPrice": 0.30, "sellPrice": 0.80, "lastTradePrice": 0.62, "outcomePrices": json.dumps(["0.55", "0.45"]),
    })
    assert exchange.parse_ticker(wide, market)["last"] == pytest.approx(0.55)
    assert exchange.parse_ticker(wide, market)["info"]["lastTradePrice"] == 0.62


@pytest.mark.parametrize("client", [PolymarketCCXT, PolymarketCCXTSync])
def test_midpoint_still_wins(client):
    exchange = client({})
    market = _outcome_market(exchange, "No", _NO_TOKEN)
    ticker = exchange.parse_ticker(
        exchange.extend({}, _gamma_market(), {"midpoint": 0.051, "buyPrice": 0.04, "sellPrice": 0.06}), market
    )
    assert ticker["last"] == pytest.approx(0.051)


@pytest.mark.asyncio
async def test_fetch_trades_keeps_only_the_requested_token():
    exchange = PolymarketCCXT({})
    market = _outcome_market(exchange, "No", _NO_TOKEN)
    exchange.set_markets([market])
    rows = [
        {"asset": _YES_TOKEN, "conditionId": "0xcondition", "side": "BUY", "price": 0.95, "size": 10,
         "timestamp": 1700000000, "transactionHash": "0x1"},
        {"asset": _NO_TOKEN, "conditionId": "0xcondition", "side": "BUY", "price": 0.05, "size": 10,
         "timestamp": 1700000001, "transactionHash": "0x2"},
    ]
    with (
        mock.patch.object(exchange, "load_markets", new=mock.AsyncMock()),
        mock.patch.object(exchange, "data_public_get_trades", new=mock.AsyncMock(return_value=rows)) as get_trades,
    ):
        trades = await exchange.fetch_trades(market["symbol"], limit=5)
    await exchange.close()

    assert get_trades.call_args.args[0]["limit"] == 20  # both outcome tokens come back, one is dropped
    assert [trade["price"] for trade in trades] == [0.05]


@pytest.mark.asyncio
async def test_fetch_trades_does_not_filter_markets_without_token_ids():
    exchange = PolymarketCCXT({})
    gamma = exchange.extend({}, _gamma_market(), {"clobTokenIds": None})
    market = exchange.parse_market(exchange.extend({}, gamma, {"id": "500"}))
    exchange.set_markets([market])
    rows = [{"asset": _YES_TOKEN, "conditionId": "0xcondition", "side": "BUY", "price": 0.95, "size": 10,
             "timestamp": 1700000000, "transactionHash": "0x1"}]
    with (
        mock.patch.object(exchange, "load_markets", new=mock.AsyncMock()),
        mock.patch.object(exchange, "data_public_get_trades", new=mock.AsyncMock(return_value=rows)) as get_trades,
    ):
        trades = await exchange.fetch_trades(market["symbol"], limit=5)
    await exchange.close()

    assert get_trades.call_args.args[0]["limit"] == 5  # nothing is filtered, so no over-fetch
    assert len(trades) == 1


def test_sync_fetch_trades_keeps_only_the_requested_token():
    exchange = PolymarketCCXTSync({})
    market = _outcome_market(exchange, "No", _NO_TOKEN)
    exchange.set_markets([market])
    rows = [
        {"asset": _YES_TOKEN, "conditionId": "0xcondition", "side": "BUY", "price": 0.95, "size": 10,
         "timestamp": 1700000000, "transactionHash": "0x1"},
        {"asset_id": _NO_TOKEN, "conditionId": "0xcondition", "side": "BUY", "price": 0.05, "size": 10,
         "timestamp": 1700000001, "transactionHash": "0x2"},
    ]
    with (
        mock.patch.object(exchange, "load_markets", new=mock.Mock()),
        mock.patch.object(exchange, "data_public_get_trades", new=mock.Mock(return_value=rows)) as get_trades,
    ):
        trades = exchange.fetch_trades(market["symbol"], limit=5)

    assert get_trades.call_args.args[0]["limit"] == 20
    assert [trade["price"] for trade in trades] == [0.05]


def test_clob_token_ids_null_does_not_crash():
    exchange = PolymarketCCXT({})
    gamma = exchange.extend({}, _gamma_market(), {"clobTokenIds": "null"})
    market = exchange.parse_market(exchange.extend({}, gamma, {"id": "500"}))
    assert exchange.parse_ticker(gamma, market)["last"] == pytest.approx(0.95)


@pytest.mark.parametrize("client", [PolymarketCCXT, PolymarketCCXTSync])
def test_quote_midpoint_is_exact_and_includes_a_spread_of_ten_cents(client):
    exchange = client({})
    market = _outcome_market(exchange, "No", _NO_TOKEN)
    # 0.55 - 0.45 is 0.10000000000000003 in floats: the 0.10 bound must still accept it
    ticker = exchange.parse_ticker(exchange.extend({}, _gamma_market(), {"buyPrice": 0.45, "sellPrice": 0.55}), market)
    assert ticker["last"] == 0.5
    ticker = exchange.parse_ticker(exchange.extend({}, _gamma_market(), {"buyPrice": 0.1, "sellPrice": 0.2}), market)
    assert ticker["last"] == 0.15


@pytest.mark.parametrize("client", [PolymarketCCXT, PolymarketCCXTSync])
def test_no_token_daily_change_is_the_opposite_of_the_market_change(client):
    exchange = client({})
    gamma = exchange.extend({}, _gamma_market(), {"oneDayPriceChange": 0.1})
    yes = exchange.parse_ticker(gamma, _outcome_market(exchange, "Yes", _YES_TOKEN))
    no = exchange.parse_ticker(gamma, _outcome_market(exchange, "No", _NO_TOKEN))
    assert yes["percentage"] is not None and no["percentage"] is not None
    assert no["percentage"] == pytest.approx(-yes["percentage"])


@pytest.mark.asyncio
async def test_fetch_trades_without_limit_over_fetches():
    exchange = PolymarketCCXT({})
    market = _outcome_market(exchange, "No", _NO_TOKEN)
    exchange.set_markets([market])
    with (
        mock.patch.object(exchange, "load_markets", new=mock.AsyncMock()),
        mock.patch.object(exchange, "data_public_get_trades", new=mock.AsyncMock(return_value=[])) as get_trades,
    ):
        await exchange.fetch_trades(market["symbol"])
    await exchange.close()

    assert get_trades.call_args.args[0]["limit"] == 400
