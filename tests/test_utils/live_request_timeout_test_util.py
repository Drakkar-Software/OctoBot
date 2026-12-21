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

import collections.abc
import typing

import pytest

import ccxt
import octobot_trading.errors as trading_errors

T = typing.TypeVar("T")

_REQUEST_TIMEOUT_TOKEN = "RequestTimeout"


def _validate_markers(markers: collections.abc.Sequence[str]) -> None:
    if not markers:
        raise ValueError("markers must be a non-empty sequence of identity strings")


def _exception_cause_chain(exc: BaseException) -> typing.Iterator[BaseException]:
    current: BaseException | None = exc
    while current is not None:
        yield current
        current = current.__cause__


def _chain_message_text(exc: BaseException) -> str:
    parts: list[str] = []
    for chain_exception in _exception_cause_chain(exc):
        parts.append(str(chain_exception))
    return " ".join(parts)


def _node_has_request_timeout_nature(exc: BaseException) -> bool:
    if isinstance(exc, ccxt.RequestTimeout):
        return True
    if isinstance(exc, trading_errors.NetworkError) and _REQUEST_TIMEOUT_TOKEN in str(exc):
        return True
    return False


def _chain_has_request_timeout_nature(exc: BaseException) -> bool:
    for chain_exception in _exception_cause_chain(exc):
        if _node_has_request_timeout_nature(chain_exception):
            return True
    return False


def _marker_matches_chain_text(chain_text_lower: str, markers: collections.abc.Sequence[str]) -> bool:
    for marker in markers:
        if marker.lower() in chain_text_lower:
            return True
    return False


def is_request_timeout_for(exc: BaseException, *, markers: collections.abc.Sequence[str]) -> bool:
    _validate_markers(markers)
    if not _chain_has_request_timeout_nature(exc):
        return False
    chain_text_lower = _chain_message_text(exc).lower()
    return _marker_matches_chain_text(chain_text_lower, markers)


def call_skipping_request_timeout(
    operation: typing.Callable[[], T],
    *,
    markers: collections.abc.Sequence[str],
    skip_label: str,
) -> T:
    _validate_markers(markers)
    try:
        return operation()
    except BaseException as exc:
        if is_request_timeout_for(exc, markers=markers):
            pytest.skip(f"{skip_label} unavailable: {exc}")
        raise


async def async_call_skipping_request_timeout(
    operation: typing.Callable[[], typing.Awaitable[T]],
    *,
    markers: collections.abc.Sequence[str],
    skip_label: str,
) -> T:
    _validate_markers(markers)
    try:
        return await operation()
    except BaseException as exc:
        if is_request_timeout_for(exc, markers=markers):
            pytest.skip(f"{skip_label} unavailable: {exc}")
        raise