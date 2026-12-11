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

USER = "0x0000000000000000000000000000000000000001"


def _v2_position(token_id, condition_id, size, redeemable=False):
    # snake_case row as returned by GET https://data-api.polymarket.com/v2/positions
    return {
        "proxy_wallet": USER,
        "token_id": token_id,
        "condition_id": condition_id,
        "current_size": size,
        "avg_price": 0.4,
        "entry_cost_usdc": size * 0.4,
        "current_price": 0.5,
        "current_value": size * 0.5,
        "total_size": size,
        "realized_pnl": 0.0,
        "unrealized_pnl": size * 0.1,
        "redeemable": redeemable,
        "mergeable": False,
        "title": "Synthetic market",
        "outcome": "Yes",
        "opposite_token_id": token_id + "9",
        "end_date": "2099-01-01",
    }


def _v2_page(rows, next_cursor=None):
    return {
        "data": rows,
        "pagination": {"limit": len(rows), "has_more": next_cursor is not None, "next_cursor": next_cursor},
    }


def _gamma_market(index):
    # raw market as returned by Gamma /markets and /markets/keyset
    return {
        "id": str(1000 + index),
        "conditionId": f"0xcondition{index}",
        "question": f"Synthetic question {index}?",
        "questionID": f"0xquestion{index}",
        "slug": f"synthetic-question-{index}",
        "active": True,
        "closed": False,
        "archived": False,
        "outcomes": json.dumps(["Yes", "No"]),
        "outcomePrices": json.dumps(["0.6", "0.4"]),
        "clobTokenIds": json.dumps([f"{index}1", f"{index}2"]),
        "endDateIso": "2099-01-01",
        "orderPriceMinTickSize": 0.01,
        "orderMinSize": 5,
    }


def _recording_request(responses):
    calls = []
    queue = list(responses)

    async def request(path, api="public", method="GET", params={}, headers=None, body=None, config={}):
        calls.append({"path": path, "api": api, "method": method, "params": dict(params)})
        return queue.pop(0)

    return calls, request


def test_data_api_urls_use_v2():
    exchange = PolymarketCCXT({})
    request = exchange.sign("positions", ["data", "public"], "GET", {"api_type": "data", "user": USER})
    assert request["url"] == f"https://data-api.polymarket.com/v2/positions?user={USER}"


def test_gamma_keyset_url():
    exchange = PolymarketCCXT({})
    request = exchange.sign("markets/keyset", ["gamma", "public"], "GET",
                            {"api_type": "gamma", "limit": 100, "after_cursor": "abc"})
    assert request["url"] == "https://gamma-api.polymarket.com/markets/keyset?limit=100&after_cursor=abc"


@pytest.mark.asyncio
async def test_positions_follow_cursor_normalize_and_apply_v1_defaults():
    exchange = PolymarketCCXT({})
    calls, request = _recording_request([
        _v2_page([_v2_position("11", "0xc1", 10.0), _v2_position("12", "0xc1", 0.5)], next_cursor="page2"),
        _v2_page([
            _v2_position("21", "0xc2", 3.0),
            _v2_position("22", "0xc2", 4.0, redeemable=True),
            dict(_v2_position("23", "0xc2", 0), current_size="0.2"),  # v2 may send numbers as strings
            dict(_v2_position("24", "0xc2", 0), current_size="7.5"),
        ]),
    ])
    with mock.patch.object(exchange, "request", new=request):
        rows = await exchange.data_public_get_positions({"user": USER, "offset": 0})

    assert [call["path"] for call in calls] == ["positions", "positions"]
    assert all(call["api"] == ["data", "public"] for call in calls)
    assert "offset" not in calls[0]["params"]  # v2 is cursor only
    assert calls[0]["params"]["limit"] == 100
    assert "cursor" not in calls[0]["params"]
    assert calls[1]["params"]["cursor"] == "page2"
    # sizeThreshold(default 1) drops the dust rows; resolved(redeemable) rows are kept by default
    assert [row["asset"] for row in rows] == ["11", "21", "22", "24"]
    first = rows[0]
    assert first["conditionId"] == "0xc1"
    assert first["size"] == 10.0
    assert first["curPrice"] == 0.5
    assert first["initialValue"] == 4.0
    assert first["avgPrice"] == 0.4
    assert first["oppositeAsset"] == "119"
    assert first["proxyWallet"] == USER


@pytest.mark.asyncio
async def test_positions_explicit_filters_and_limit():
    exchange = PolymarketCCXT({})
    calls, request = _recording_request([
        _v2_page([_v2_position("11", "0xc1", 0.5), _v2_position("12", "0xc1", 4.0, redeemable=True)],
                 next_cursor="page2"),
        _v2_page([_v2_position("13", "0xc1", 0.2, redeemable=True), _v2_position("14", "0xc1", 9.0, redeemable=True)],
                 next_cursor="page3"),
    ])
    with mock.patch.object(exchange, "request", new=request):
        rows = await exchange.data_public_get_positions(
            {"user": USER, "limit": 2, "sizeThreshold": 0.3, "redeemable": True}
        )

    # an explicit limit returns one v1 page: pages are followed until `limit` rows pass the filters
    assert len(calls) == 2
    params = calls[0]["params"]
    assert params["limit"] == 100  # full pages: rows are filtered client-side
    assert "sizeThreshold" not in params and "redeemable" not in params
    # redeemable=True: resolved positions only, as in v1; 0.2 is under sizeThreshold
    assert [row["asset"] for row in rows] == ["12", "14"]


@pytest.mark.asyncio
async def test_resolved_rows_do_not_use_up_max_rows():
    exchange = PolymarketCCXT({"options": {"dataApi": {
        "positionsPageSize": 2, "maxRows": 2, "hideRedeemablePositions": True,
    }}})
    calls, request = _recording_request([
        _v2_page([_v2_position("11", "0xc1", 5.0, redeemable=True), _v2_position("12", "0xc1", 5.0, redeemable=True)],
                 next_cursor="p2"),
        _v2_page([_v2_position("13", "0xc1", 5.0), _v2_position("14", "0xc1", 5.0, redeemable=True)], next_cursor="p3"),
        _v2_page([_v2_position("15", "0xc1", 5.0)], next_cursor="p4"),
    ])
    with mock.patch.object(exchange, "request", new=request):
        rows = await exchange.data_public_get_positions({"user": USER})

    assert len(calls) == 3
    assert [row["asset"] for row in rows] == ["13", "15"]


@pytest.mark.asyncio
async def test_positions_mergeable_filter():
    exchange = PolymarketCCXT({})
    calls, request = _recording_request([
        _v2_page([_v2_position("11", "0xc1", 5.0), dict(_v2_position("12", "0xc1", 5.0), mergeable=True)]),
    ])
    with mock.patch.object(exchange, "request", new=request):
        rows = await exchange.data_public_get_positions({"user": USER, "mergeable": True})

    assert "mergeable" not in calls[0]["params"]
    assert [row["asset"] for row in rows] == ["12"]


@pytest.mark.asyncio
async def test_positions_paging_stops_at_max_rows():
    exchange = PolymarketCCXT({"options": {"dataApi": {"positionsPageSize": 1, "maxRows": 2}}})
    calls, request = _recording_request([
        _v2_page([_v2_position("11", "0xc1", 2.0)], next_cursor="p2"),
        _v2_page([_v2_position("12", "0xc1", 2.0)], next_cursor="p3"),
        _v2_page([_v2_position("13", "0xc1", 2.0)], next_cursor="p4"),
    ])
    with mock.patch.object(exchange, "request", new=request):
        rows = await exchange.data_public_get_positions({"user": USER})

    assert len(calls) == 2
    assert [row["asset"] for row in rows] == ["11", "12"]


@pytest.mark.asyncio
async def test_closed_positions_and_traded_use_v2_routes():
    exchange = PolymarketCCXT({})
    calls, request = _recording_request([
        _v2_page([_v2_position("11", "0xc1", 2.0, redeemable=True)]),
        {"data": {"trades": 42, "volume": 1000.0}},
    ])
    with mock.patch.object(exchange, "request", new=request):
        closed = await exchange.data_public_get_closed_positions({"user": USER})
        traded = await exchange.data_public_get_traded({"user": USER})

    assert calls[0]["path"] == "positions"
    assert calls[0]["params"]["status"] == "CLOSED"
    assert [row["asset"] for row in closed] == ["11"]  # closed rows are not filtered
    assert calls[1]["path"] == "user-stats"
    assert traded == {"user": USER, "traded": 42}  # v1 shape; v2 only counts trades


@pytest.mark.asyncio
async def test_market_param_becomes_condition():
    exchange = PolymarketCCXT({})
    calls, request = _recording_request([
        {"data": [{"condition_id": "0xc1", "value": 12.5}]},
        _v2_page([{"token_id": "11", "condition_id": "0xc1", "side": "BUY", "price": 0.5, "size": 3}]),
    ])
    with mock.patch.object(exchange, "request", new=request):
        interest = await exchange.data_public_get_open_interest({"market": ["0xc1", "0xc2"]})
        trades = await exchange.data_public_get_trades({"market": "0xc1", "limit": 10, "offset": 0})

    assert calls[0]["path"] == "oi"
    assert calls[0]["params"]["condition"] == "0xc1,0xc2"
    assert "market" not in calls[0]["params"]
    assert interest == [{"market": "0xc1", "value": 12.5}]
    assert calls[1]["params"] == {"api_type": "data", "condition": "0xc1", "limit": 10}
    assert trades[0]["asset"] == "11"


@pytest.mark.asyncio
async def test_fetch_markets_pages_keyset_until_last_page():
    exchange = PolymarketCCXT({})
    calls, request = _recording_request([
        {"markets": [_gamma_market(1), _gamma_market(2)], "next_cursor": "c2"},
        {"markets": [_gamma_market(3)]},
    ])
    with mock.patch.object(exchange, "request", new=request):
        markets = await exchange.fetch_markets()

    assert [call["path"] for call in calls] == ["markets/keyset", "markets/keyset"]
    first = calls[0]["params"]
    assert first["limit"] == 100
    assert first["order"] == "volume24hr"
    assert first["ascending"] is False
    assert first["closed"] is False
    assert "offset" not in first and "after_cursor" not in first
    assert calls[1]["params"]["after_cursor"] == "c2"
    # one ccxt market per outcome token
    assert sorted(market["id"] for market in markets) == ["11", "12", "21", "22", "31", "32"]


@pytest.mark.asyncio
async def test_fetch_markets_stops_at_max_markets():
    exchange = PolymarketCCXT({"options": {"fetchMarkets": {"maxMarkets": 3, "pageSize": 2}}})
    calls, request = _recording_request([
        {"markets": [_gamma_market(1), _gamma_market(2)], "next_cursor": "c2"},
        {"markets": [_gamma_market(3), _gamma_market(4)], "next_cursor": "c3"},
        {"markets": [_gamma_market(5)]},
    ])
    with mock.patch.object(exchange, "request", new=request):
        markets = await exchange.fetch_markets()

    assert len(calls) == 2
    assert calls[0]["params"]["limit"] == 2
    assert sorted(market["id"] for market in markets) == ["11", "12", "21", "22", "31", "32"]


@pytest.mark.asyncio
async def test_positions_in_unloaded_markets_are_resolved_and_kept_on_reload():
    exchange = PolymarketCCXT({})
    loaded = exchange.parse_gamma_markets([_gamma_market(1)])
    exchange.set_markets(loaded)
    calls, request = _recording_request([
        _v2_page([_v2_position("11", "0xcondition1", 5.0), _v2_position("71", "0xcondition7", 5.0)]),
        [_gamma_market(7)],  # Gamma /markets?condition_ids=...
        {"markets": [_gamma_market(1)]},  # next fetch_markets
        [_gamma_market(7)],  # the on-demand market is re-fetched on reload
    ])
    with (
        mock.patch.object(exchange, "request", new=request),
        mock.patch.object(exchange, "load_markets", new=mock.AsyncMock()),
    ):
        positions = await exchange.fetch_user_positions(USER)
        reloaded = await exchange.fetch_markets()

    assert calls[1]["path"] == "markets?condition_ids=0xcondition7&limit=100"  # repeated condition_ids, one per id
    assert calls[1]["api"] == ["gamma", "public"]
    assert "71" in exchange.markets_by_id and "72" in exchange.markets_by_id
    assert "11" in exchange.markets_by_id
    assert len(positions) == 2
    assert sorted(market["id"] for market in reloaded) == ["11", "12", "71", "72"]
    assert calls[3]["path"] == "markets?condition_ids=0xcondition7&limit=100"


@pytest.mark.asyncio
async def test_on_demand_markets_gamma_no_longer_returns_are_dropped_on_reload():
    exchange = PolymarketCCXT({})
    exchange.extra_markets = {m["symbol"]: m for m in exchange.parse_gamma_markets([_gamma_market(7)])}
    calls, request = _recording_request([{"markets": [_gamma_market(1)]}, [], []])
    with mock.patch.object(exchange, "request", new=request):
        markets = await exchange.fetch_markets()

    assert calls[2]["path"].endswith("&closed=true")
    assert sorted(market["id"] for market in markets) == ["11", "12"]
    assert exchange.extra_markets == {}


@pytest.mark.asyncio
async def test_known_markets_do_not_trigger_lookup():
    exchange = PolymarketCCXT({})
    exchange.set_markets(exchange.parse_gamma_markets([_gamma_market(1)]))
    calls, request = _recording_request([_v2_page([_v2_position("11", "0xcondition1", 5.0)])])
    with (
        mock.patch.object(exchange, "request", new=request),
        mock.patch.object(exchange, "load_markets", new=mock.AsyncMock()),
    ):
        await exchange.fetch_user_positions(USER)

    assert [call["path"] for call in calls] == ["positions"]


def test_sync_client_pages_keyset():
    exchange = PolymarketCCXTSync({})
    calls = []
    responses = [{"markets": [_gamma_market(1)], "next_cursor": "c2"}, {"markets": [_gamma_market(2)]}]

    def request(path, api="public", method="GET", params={}, headers=None, body=None, config={}):
        calls.append({"path": path, "params": dict(params)})
        return responses.pop(0)

    with mock.patch.object(exchange, "request", new=request):
        markets = exchange.fetch_markets()

    assert [call["params"].get("after_cursor") for call in calls] == [None, "c2"]
    assert sorted(market["id"] for market in markets) == ["11", "12", "21", "22"]


@pytest.mark.asyncio
async def test_offset_is_emulated_with_cursors():
    exchange = PolymarketCCXT({})
    activity = [{"proxy_wallet": USER, "transaction_hash": f"0x{i}", "type": "TRADE"} for i in range(6)]
    calls, request = _recording_request([
        _v2_page(activity[0:3], next_cursor="p2"),
        _v2_page(activity[3:6], next_cursor="p3"),
    ])
    with mock.patch.object(exchange, "request", new=request):
        rows = await exchange.data_public_get_activity({"user": USER, "limit": 2, "offset": 3})

    assert all("offset" not in call["params"] for call in calls)  # v2 answers 400 to offset
    assert calls[0]["params"]["limit"] == 5
    assert calls[1]["params"]["cursor"] == "p2"
    assert [row["transactionHash"] for row in rows] == ["0x3", "0x4"]


@pytest.mark.asyncio
async def test_fetch_markets_skips_duplicates_across_pages():
    exchange = PolymarketCCXT({})
    calls, request = _recording_request([
        {"markets": [_gamma_market(1), _gamma_market(2)], "next_cursor": "c2"},
        {"markets": [_gamma_market(2), _gamma_market(3)]},  # market 2 moved down the volume ranking
    ])
    with mock.patch.object(exchange, "request", new=request):
        markets = await exchange.fetch_markets()

    assert sorted(market["id"] for market in markets) == ["11", "12", "21", "22", "31", "32"]


@pytest.mark.asyncio
async def test_conditions_gamma_does_not_return_are_not_looked_up_again():
    exchange = PolymarketCCXT({})
    exchange.set_markets(exchange.parse_gamma_markets([_gamma_market(1)]))
    position_page = _v2_page([_v2_position("81", "0xarchived", 5.0)])
    calls, request = _recording_request([position_page, [], [], position_page])
    with (
        mock.patch.object(exchange, "request", new=request),
        mock.patch.object(exchange, "load_markets", new=mock.AsyncMock()),
    ):
        await exchange.fetch_user_positions(USER)
        await exchange.fetch_user_positions(USER)

    assert [call["path"] for call in calls] == [
        "positions",
        "markets?condition_ids=0xarchived&limit=100",
        "markets?condition_ids=0xarchived&limit=100&closed=true",  # Gamma hides closed markets by default
        "positions",
    ]


@pytest.mark.asyncio
async def test_unresolved_conditions_are_retried_after_the_delay():
    exchange = PolymarketCCXT({"options": {"unresolvedMarketsRetryDelay": 1000}})
    exchange.set_markets(exchange.parse_gamma_markets([_gamma_market(1)]))
    position_page = _v2_page([_v2_position("71", "0xcondition7", 5.0)])
    calls, request = _recording_request([position_page, [], [], position_page, [], [_gamma_market(7)]])
    clock = [10_000]
    with (
        mock.patch.object(exchange, "request", new=request),
        mock.patch.object(exchange, "load_markets", new=mock.AsyncMock()),
        mock.patch.object(exchange, "milliseconds", side_effect=lambda: clock[0]),
    ):
        await exchange.fetch_user_positions(USER)
        clock[0] = 12_000  # past the 1000 ms retry delay
        await exchange.fetch_user_positions(USER)

    assert len(calls) == 6
    assert calls[5]["path"].endswith("&closed=true")
    assert "71" in exchange.markets_by_id
    assert exchange.unresolved_condition_ids == {}


@pytest.mark.asyncio
async def test_holders_keep_v1_token_key():
    exchange = PolymarketCCXT({})
    calls, request = _recording_request([
        {"data": [{"token_id": "11", "holders": [{"proxy_wallet": USER, "amount": 5.0}]}]},
    ])
    with mock.patch.object(exchange, "request", new=request):
        holders = await exchange.data_public_get_holders({"market": "0xc1"})

    assert calls[0]["params"]["condition"] == "0xc1"
    assert holders == [{"token": "11", "holders": [{"proxyWallet": USER, "amount": 5.0}]}]


@pytest.mark.asyncio
async def test_cursor_followed_without_has_more_and_unwrapped_responses():
    exchange = PolymarketCCXT({})
    calls, request = _recording_request([
        {"data": [_v2_position("11", "0xc1", 5.0)], "pagination": {"next_cursor": "p2"}},
        {"data": [_v2_position("12", "0xc1", 5.0)], "pagination": {"next_cursor": None}},
        {"proxy_wallet": USER, "value": 12.5},  # no {data} envelope
    ])
    with mock.patch.object(exchange, "request", new=request):
        rows = await exchange.data_public_get_positions({"user": USER})
        value = await exchange.data_public_get_total_value({"user": USER})

    assert [row["asset"] for row in rows] == ["11", "12"]
    assert value == {"proxyWallet": USER, "value": 12.5}


@pytest.mark.asyncio
async def test_resolved_positions_do_not_trigger_market_lookup():
    exchange = PolymarketCCXT({})
    exchange.set_markets(exchange.parse_gamma_markets([_gamma_market(1)]))
    calls, request = _recording_request([_v2_page([_v2_position("71", "0xcondition7", 5.0, redeemable=True)])])
    with (
        mock.patch.object(exchange, "request", new=request),
        mock.patch.object(exchange, "load_markets", new=mock.AsyncMock()),
    ):
        positions = await exchange.fetch_user_positions(USER)

    assert [call["path"] for call in calls] == ["positions"]
    assert len(positions) == 1
