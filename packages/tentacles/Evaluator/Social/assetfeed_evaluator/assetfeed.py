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
import asyncio
import os
import re

import aiohttp

import octobot_commons.enums as commons_enums
import octobot_services.constants as services_constants
import octobot_evaluators.evaluators as evaluators
import tentacles.Services.Services_feeds as Services_feeds

ASSETFEED_API_KEY_ENV = "ASSETFEED_API_KEY"
ASSETFEED_CLASSIFY_URL = "https://api.assetfeed.com/api/v1/classifier/classify"
ASSETFEED_MAX_TEXT_LENGTH = 6000
ASSETFEED_TIMEOUT_SECONDS = 30
ASSETFEED_NO_PROMO_LABEL = "none"
# OctoBot convention: -1 is a buy signal, 1 is a sell signal
ASSETFEED_DIRECTION_TO_EVAL_NOTE = {"long": -1, "short": 1, "neutral": 0}


class AssetFeedClassifierEvaluator(evaluators.SocialEvaluator):
    SERVICE_FEED_CLASS = Services_feeds.TelegramServiceFeed if hasattr(Services_feeds, 'TelegramServiceFeed') else None

    def init_user_inputs(self, inputs: dict) -> None:
        channels_config = self.UI.user_input(services_constants.CONFIG_TELEGRAM_CHANNEL,
                                             commons_enums.UserInputTypes.STRING_ARRAY,
                                             [], inputs, item_title="Channel name",
                                             title="Name of the watched channels")
        self.feed_config[services_constants.CONFIG_TELEGRAM_CHANNEL] = channels_config

    @staticmethod
    def labels_to_eval_note(labels: dict):
        """
        :param labels: the "data.labels" object of an AssetFeed classifier response
        :return: the evaluation note (-1 to 1) or None when the post is promotion or has no usable direction
        """
        if (labels.get("promo") or {}).get("label", ASSETFEED_NO_PROMO_LABEL) != ASSETFEED_NO_PROMO_LABEL:
            return None
        return ASSETFEED_DIRECTION_TO_EVAL_NOTE.get(labels.get("direction"))

    async def _feed_callback(self, data):
        text = data.get(services_constants.CONFIG_GROUP_MESSAGE_DESCRIPTION) if data else None
        if not (text and self._is_interested_by_this_notification(text)):
            return
        labels = await self._classify(text)
        note = None if labels is None else self.labels_to_eval_note(labels)
        if note is None:
            self.logger.debug("AssetFeed: post ignored (promotion, no direction or classification failed)")
            return
        self.eval_note = note
        await self.evaluation_completed(self.cryptocurrency, self.symbol,
                                        eval_time=self.get_current_exchange_time(),
                                        eval_note_description=f"AssetFeed direction: {labels['direction']}")

    def _is_interested_by_this_notification(self, text: str) -> bool:
        names = [name for name in (self.symbol.split("/")[0] if self.symbol else None, self.cryptocurrency) if name]
        return any(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE) for name in names)

    async def _classify(self, text: str):
        api_key = os.getenv(ASSETFEED_API_KEY_ENV)
        if not api_key:
            self.logger.error(f"{ASSETFEED_API_KEY_ENV} environment variable is not set: AssetFeed key required "
                              f"to classify posts.")
            return None
        form = aiohttp.FormData()
        form.add_field("text", text[:ASSETFEED_MAX_TEXT_LENGTH])
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=ASSETFEED_TIMEOUT_SECONDS)) as session:
                async with session.post(ASSETFEED_CLASSIFY_URL, data=form,
                                        headers={"Authorization": f"Bearer {api_key}"}) as resp:
                    if resp.status != 200:
                        self.logger.error(f"AssetFeed classifier request failed with status {resp.status} "
                                          f"(401: invalid key, 402: no credits, 429: rate limit).")
                        return None
                    return (await resp.json())["data"]["labels"]
        except (aiohttp.ClientError, asyncio.TimeoutError, KeyError, TypeError, ValueError) as err:
            self.logger.error(f"AssetFeed classifier request failed: {err.__class__.__name__}: {err}")
            return None

    @classmethod
    def get_is_cryptocurrencies_wildcard(cls) -> bool:
        return False

    @classmethod
    def get_is_cryptocurrency_name_wildcard(cls) -> bool:
        return False

    @classmethod
    def get_is_symbol_wildcard(cls) -> bool:
        return False

    def _get_tentacle_registration_topic(self, all_symbols_by_crypto_currencies, time_frames, real_time_time_frames):
        # social evaluators are not time frame dependant
        return [self.cryptocurrency], [self.symbol], [self.time_frame]
