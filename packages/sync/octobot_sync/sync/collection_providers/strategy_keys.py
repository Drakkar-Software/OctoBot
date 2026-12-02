#  Drakkar-Software OctoBot-Sync
#  Copyright (c) 2025 Drakkar-Software, All rights reserved.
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


import typing


def strategy_item_key(strategy_id: str, version: str) -> str:
    return f"{strategy_id}@{version}"


def strategy_item_key_from_strategy(strategy: typing.Any) -> str:
    return strategy_item_key(strategy.id, strategy.version)


def split_strategy_item_key(item_key: str) -> tuple[str, str]:
    strategy_id, version = item_key.rsplit("@", 1)
    return strategy_id, version