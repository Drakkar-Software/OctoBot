#  Drakkar-Software OctoBot-Trading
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
import decimal

import mock

import octobot_trading.constants as constants
import octobot_trading.personal_data as personal_data
import octobot_trading.enums as enums
import octobot_trading.storage.orders_storage as orders_storage


def _minimal_origin_value(**overrides):
    origin_value = {
        enums.ExchangeConstantsOrderColumns.AMOUNT.value: "10",
        enums.ExchangeConstantsOrderColumns.COST.value: "700",
        enums.ExchangeConstantsOrderColumns.FILLED.value: "0",
        enums.ExchangeConstantsOrderColumns.PRICE.value: "70",
        enums.ExchangeConstantsOrderColumns.FEE.value: {
            enums.FeePropertyColumns.COST.value: "0.1",
        },
    }
    origin_value.update(overrides)
    return origin_value


class TestRestoreOrderStorageOriginValue:
    def test_converts_all_present_numeric_fields(self):
        origin_value = _minimal_origin_value()
        restored_origin_value = orders_storage.restore_order_storage_origin_value(origin_value)
        assert restored_origin_value[enums.ExchangeConstantsOrderColumns.AMOUNT.value] == decimal.Decimal("10")
        assert restored_origin_value[enums.ExchangeConstantsOrderColumns.COST.value] == decimal.Decimal("700")
        assert restored_origin_value[enums.ExchangeConstantsOrderColumns.FILLED.value] == decimal.Decimal("0")
        assert restored_origin_value[enums.ExchangeConstantsOrderColumns.PRICE.value] == decimal.Decimal("70")
        assert restored_origin_value[enums.ExchangeConstantsOrderColumns.FEE.value][
            enums.FeePropertyColumns.COST.value
        ] == decimal.Decimal("0.1")

    def test_skips_missing_numeric_fields(self):
        origin_value = _minimal_origin_value()
        del origin_value[enums.ExchangeConstantsOrderColumns.COST.value]
        del origin_value[enums.ExchangeConstantsOrderColumns.FILLED.value]
        restored_origin_value = orders_storage.restore_order_storage_origin_value(origin_value)
        assert enums.ExchangeConstantsOrderColumns.COST.value not in restored_origin_value
        assert enums.ExchangeConstantsOrderColumns.FILLED.value not in restored_origin_value
        assert restored_origin_value[enums.ExchangeConstantsOrderColumns.AMOUNT.value] == decimal.Decimal("10")
        assert restored_origin_value[enums.ExchangeConstantsOrderColumns.PRICE.value] == decimal.Decimal("70")

    def test_skips_when_fee_key_missing(self):
        origin_value = _minimal_origin_value()
        del origin_value[enums.ExchangeConstantsOrderColumns.FEE.value]
        restored_origin_value = orders_storage.restore_order_storage_origin_value(origin_value)
        assert enums.ExchangeConstantsOrderColumns.FEE.value not in restored_origin_value
        assert restored_origin_value[enums.ExchangeConstantsOrderColumns.AMOUNT.value] == decimal.Decimal("10")

    def test_skips_when_fee_has_no_cost(self):
        origin_value = _minimal_origin_value(
            **{
                enums.ExchangeConstantsOrderColumns.FEE.value: {
                    enums.FeePropertyColumns.CURRENCY.value: "USDT",
                },
            }
        )
        restored_origin_value = orders_storage.restore_order_storage_origin_value(origin_value)
        assert restored_origin_value[enums.ExchangeConstantsOrderColumns.FEE.value] == {
            enums.FeePropertyColumns.CURRENCY.value: "USDT",
        }

    def test_empty_origin_dict(self):
        origin_value = {}
        restored_origin_value = orders_storage.restore_order_storage_origin_value(origin_value)
        assert restored_origin_value == {}


def _fetched_order_dict(exchange_id: str, **overrides):
    order_dict = {
        enums.ExchangeConstantsOrderColumns.EXCHANGE_ID.value: exchange_id,
        enums.ExchangeConstantsOrderColumns.SYMBOL.value: "BTC/USDT",
        enums.ExchangeConstantsOrderColumns.SIDE.value: enums.TradeOrderSide.BUY.value,
        enums.ExchangeConstantsOrderColumns.TYPE.value: enums.TradeOrderType.LIMIT.value,
        enums.ExchangeConstantsOrderColumns.PRICE.value: 70.0,
        enums.ExchangeConstantsOrderColumns.AMOUNT.value: 1.0,
        enums.ExchangeConstantsOrderColumns.FILLED.value: 0.0,
        enums.ExchangeConstantsOrderColumns.STATUS.value: enums.OrderStatus.OPEN.value,
    }
    order_dict.update(overrides)
    return order_dict


class TestUpdateEnrichedOrder:
    def test_overwrites_pending_creation_status_with_open_from_fetch(self):
        # Known exchange id on open-orders fetch: status must replace stale pending_creation (Bug B).
        exchange_id = "kraken-limit-1"
        status_col = enums.ExchangeConstantsOrderColumns.STATUS.value
        account_orders_by_exchange_id = {
            exchange_id: {
                constants.STORAGE_ORIGIN_VALUE: _fetched_order_dict(
                    exchange_id,
                    **{status_col: enums.OrderStatus.PENDING_CREATION.value},
                ),
            }
        }
        exchange_manager = mock.Mock()
        exchange_manager.trader = mock.Mock()
        fetched_order = _fetched_order_dict(exchange_id)
        result = orders_storage.update_enriched_order(
            fetched_order, account_orders_by_exchange_id, exchange_manager
        )
        assert result[constants.STORAGE_ORIGIN_VALUE][status_col] == enums.OrderStatus.OPEN.value

    def test_updates_filled_from_fetch(self):
        # TO_UPDATE_FROM_EXCHANGE_FETCHED_ORDER_KEYS must still refresh filled on merge.
        exchange_id = "kraken-limit-2"
        filled_col = enums.ExchangeConstantsOrderColumns.FILLED.value
        account_orders_by_exchange_id = {
            exchange_id: {
                constants.STORAGE_ORIGIN_VALUE: _fetched_order_dict(exchange_id, **{filled_col: 0.0}),
            }
        }
        exchange_manager = mock.Mock()
        exchange_manager.trader = mock.Mock()
        fetched_order = _fetched_order_dict(exchange_id, **{filled_col: 0.25})
        result = orders_storage.update_enriched_order(
            fetched_order, account_orders_by_exchange_id, exchange_manager
        )
        assert decimal.Decimal(str(result[constants.STORAGE_ORIGIN_VALUE][filled_col])) == decimal.Decimal("0.25")

    def test_preserves_existing_key_not_in_fetch(self):
        # Merge overwrites only allow-listed keys; other stored fields stay unless missing from fetch.
        exchange_id = "kraken-limit-3"
        account_orders_by_exchange_id = {
            exchange_id: {
                constants.STORAGE_ORIGIN_VALUE: {
                    **_fetched_order_dict(exchange_id),
                    "clientOrderId": "keep-me",
                },
            }
        }
        exchange_manager = mock.Mock()
        exchange_manager.trader = mock.Mock()
        fetched_order = _fetched_order_dict(exchange_id)
        result = orders_storage.update_enriched_order(
            fetched_order, account_orders_by_exchange_id, exchange_manager
        )
        assert result[constants.STORAGE_ORIGIN_VALUE]["clientOrderId"] == "keep-me"

    def test_creates_new_enriched_order_for_unknown_exchange_id(self):
        # No stored row: fetch still creates enriched order via create_order_instance_from_raw.
        exchange_manager = mock.Mock()
        exchange_manager.trader = mock.Mock()
        order_instance = mock.Mock()
        with mock.patch.object(
            orders_storage.order_factory,
            "create_order_instance_from_raw",
            return_value=order_instance,
        ) as create_from_raw_mock, mock.patch.object(
            orders_storage.OrdersStorage,
            "sanitize_for_storage",
            side_effect=lambda raw_order: raw_order,
        ), mock.patch.object(
            orders_storage,
            "_format_order",
            return_value={"formatted": True},
        ) as format_order_mock:
            fetched_order = _fetched_order_dict("brand-new-id")
            result = orders_storage.update_enriched_order(fetched_order, {}, exchange_manager)
        create_from_raw_mock.assert_called_once()
        assert create_from_raw_mock.call_args.kwargs.get("force_open_or_pending_creation") is True
        format_order_mock.assert_called_once_with(order_instance, exchange_manager)
        assert result == {"formatted": True}
