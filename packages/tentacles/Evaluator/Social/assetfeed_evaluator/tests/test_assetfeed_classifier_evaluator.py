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
import aiohttp
import mock
import pytest

import octobot_commons.constants as commons_constants
import octobot_services.constants as services_constants
import tentacles.Evaluator.Social as Social
import tests.test_utils.config as test_utils_config

# All test coroutines will be treated as marked.
pytestmark = pytest.mark.asyncio


def _labels(direction="long", promo="none"):
    return {"content_type": {"label": "signal"}, "promo": {"label": promo}, "direction": direction}


def _response(status=200, payload=None):
    resp = mock.MagicMock(status=status)
    resp.json = mock.AsyncMock(return_value=payload)
    ctx = mock.MagicMock()
    ctx.__aenter__ = mock.AsyncMock(return_value=resp)
    ctx.__aexit__ = mock.AsyncMock(return_value=False)
    return ctx


def _evaluator():
    evaluator = Social.AssetFeedClassifierEvaluator(test_utils_config.load_test_tentacles_config())
    evaluator.symbol = "BTC/USDT"
    evaluator.cryptocurrency = "Bitcoin"
    evaluator.eval_note = commons_constants.START_PENDING_EVAL_NOTE
    evaluator.evaluation_completed = mock.AsyncMock()
    return evaluator


def _feed(text):
    return {services_constants.CONFIG_GROUP_MESSAGE_DESCRIPTION: text}


@pytest.mark.parametrize("labels, expected", [
    (_labels("long"), -1),
    (_labels("short"), 1),
    (_labels("neutral"), 0),
    (_labels("long", promo="pure"), None),
    (_labels("long", promo="embedded"), None),
    (_labels(None), None),
    ({}, None),
])
async def test_labels_to_eval_note(labels, expected):
    assert Social.AssetFeedClassifierEvaluator.labels_to_eval_note(labels) == expected


async def test_feed_callback_sets_note_and_sends_bearer_form(monkeypatch):
    monkeypatch.setenv("ASSETFEED_API_KEY", "key")
    evaluator = _evaluator()
    with mock.patch.object(aiohttp.ClientSession, "post",
                           return_value=_response(payload={"data": {"labels": _labels("long")}})) as post:
        await evaluator._feed_callback(_feed("BTC breaks out"))
    assert evaluator.eval_note == -1
    evaluator.evaluation_completed.assert_awaited_once()
    assert post.call_args.kwargs["headers"] == {"Authorization": "Bearer key"}
    assert post.call_args.args[0] == "https://api.assetfeed.com/api/v1/classifier/classify"


async def test_feed_callback_skips_promo(monkeypatch):
    monkeypatch.setenv("ASSETFEED_API_KEY", "key")
    evaluator = _evaluator()
    with mock.patch.object(aiohttp.ClientSession, "post",
                           return_value=_response(payload={"data": {"labels": _labels("long", "pure")}})):
        await evaluator._feed_callback(_feed("BTC giveaway, join now"))
    assert evaluator.eval_note == commons_constants.START_PENDING_EVAL_NOTE
    evaluator.evaluation_completed.assert_not_awaited()


async def test_feed_callback_ignores_unrelated_post_without_request(monkeypatch):
    monkeypatch.setenv("ASSETFEED_API_KEY", "key")
    evaluator = _evaluator()
    with mock.patch.object(aiohttp.ClientSession, "post") as post:
        await evaluator._feed_callback(_feed("ETH is moving, BTCD too"))
    post.assert_not_called()
    evaluator.evaluation_completed.assert_not_awaited()


@pytest.mark.parametrize("status", [401, 402, 429, 500])
async def test_feed_callback_survives_http_errors(monkeypatch, status):
    monkeypatch.setenv("ASSETFEED_API_KEY", "key")
    evaluator = _evaluator()
    with mock.patch.object(aiohttp.ClientSession, "post", return_value=_response(status=status)):
        await evaluator._feed_callback(_feed("BTC up"))
    evaluator.evaluation_completed.assert_not_awaited()


async def test_feed_callback_without_api_key(monkeypatch):
    monkeypatch.delenv("ASSETFEED_API_KEY", raising=False)
    evaluator = _evaluator()
    with mock.patch.object(aiohttp.ClientSession, "post") as post:
        await evaluator._feed_callback(_feed("BTC up"))
    post.assert_not_called()
    evaluator.evaluation_completed.assert_not_awaited()
