#  Drakkar-Software OctoBot-Trading
#  Copyright (c) Drakkar-Software, All rights reserved.

import decimal
import datetime

import pytest
from octobot_commons.tests.test_config import load_test_config

import octobot_protocol.models as protocol_models
import octobot_trading.enums as trading_enums
import octobot_trading.personal_data as personal_data
import octobot_trading.personal_data.orders.protocol as orders_protocol
import octobot_trading.storage.orders_storage as orders_storage
from octobot_trading.enums import TraderOrderType
from octobot_trading.exchanges.exchange_manager import ExchangeManager
from octobot_trading.exchanges.traders.trader_simulator import TraderSimulator
from octobot_trading.api.exchange import cancel_ccxt_throttle_task

_TEST_TIMESTAMP = datetime.datetime(2026, 1, 1, 12, 0, tzinfo=datetime.UTC)
_DEFAULT_SYMBOL = "BTC/USDT"
_EXCHANGE_MANAGER_NAME = "binanceus"


class TestToProtocolOrder:
    def test_defaults_optional_fields_when_missing_from_ccxt_order(self):
        ccxt_like_order = {
            trading_enums.ExchangeConstantsOrderColumns.ID.value: "order-1",
            trading_enums.ExchangeConstantsOrderColumns.EXCHANGE_ID.value: "order-1",
            trading_enums.ExchangeConstantsOrderColumns.SYMBOL.value: "BTC/USDT",
            trading_enums.ExchangeConstantsOrderColumns.PRICE.value: 10000.0,
            trading_enums.ExchangeConstantsOrderColumns.AMOUNT.value: 0.01,
            trading_enums.ExchangeConstantsOrderColumns.FILLED.value: 0.0,
            trading_enums.ExchangeConstantsOrderColumns.SIDE.value: protocol_models.Side.BUY.value,
            trading_enums.ExchangeConstantsOrderColumns.TYPE.value: protocol_models.OrderType.LIMIT.value,
            trading_enums.ExchangeConstantsOrderColumns.STATUS.value: protocol_models.OrderStatus.OPEN.value,
            trading_enums.ExchangeConstantsOrderColumns.TIMESTAMP.value: _TEST_TIMESTAMP.timestamp(),
        }

        protocol_order = orders_protocol.to_protocol_order(ccxt_like_order)

        assert protocol_order.id == "order-1"
        assert protocol_order.exchange_id == "order-1"
        assert protocol_order.trigger_above is None
        assert protocol_order.reduce_only is False
        assert protocol_order.is_active is True

    def test_exchange_id_optional_when_missing_from_order_details(self):
        ccxt_like_order = {
            trading_enums.ExchangeConstantsOrderColumns.ID.value: "order-local-1",
            trading_enums.ExchangeConstantsOrderColumns.SYMBOL.value: "BTC/USDT",
            trading_enums.ExchangeConstantsOrderColumns.PRICE.value: 10000.0,
            trading_enums.ExchangeConstantsOrderColumns.AMOUNT.value: 0.01,
            trading_enums.ExchangeConstantsOrderColumns.FILLED.value: 0.0,
            trading_enums.ExchangeConstantsOrderColumns.SIDE.value: protocol_models.Side.BUY.value,
            trading_enums.ExchangeConstantsOrderColumns.TYPE.value: protocol_models.OrderType.LIMIT.value,
            trading_enums.ExchangeConstantsOrderColumns.STATUS.value: protocol_models.OrderStatus.OPEN.value,
            trading_enums.ExchangeConstantsOrderColumns.TIMESTAMP.value: _TEST_TIMESTAMP.timestamp(),
        }

        protocol_order = orders_protocol.to_protocol_order(ccxt_like_order)

        assert protocol_order.id == "order-local-1"
        assert protocol_order.exchange_id is None


@pytest.mark.asyncio
class TestToProtocolOrderFromFormattedStorage:
    """Storage-shaped orders: `_format_order` → `to_protocol_order` (same as account persist)."""

    PARENT_EXCHANGE_ID = "parent-kraken-txid"
    PARENT_ORDER_ID = "parent-local-id"

    @staticmethod
    async def _init_exchange_and_trader():
        config = load_test_config()
        exchange_manager = ExchangeManager(config, _EXCHANGE_MANAGER_NAME)
        await exchange_manager.initialize(exchange_config_by_exchange=None)
        trader = TraderSimulator(config, exchange_manager)
        await trader.initialize()
        return exchange_manager, trader

    @staticmethod
    async def _stop(exchange_manager):
        cancel_ccxt_throttle_task()
        await exchange_manager.stop()

    async def test_to_protocol_order_serializes_chained_group_trailing_and_cancel_policy(self):
        exchange_manager, trader_inst = await self._init_exchange_and_trader()
        try:
            # Build a rich order tree (OCO groups, trailing, cancel policy) on real Order classes.
            parent_order = personal_data.BuyLimitOrder(trader_inst)
            group_1 = exchange_manager.exchange_personal_data.orders_manager.create_group(
                personal_data.OneCancelsTheOtherOrderGroup,
                active_order_swap_strategy=personal_data.StopFirstActiveOrderSwapStrategy(123),
            )
            group_2 = exchange_manager.exchange_personal_data.orders_manager.create_group(
                personal_data.OneCancelsTheOtherOrderGroup,
            )
            chained_order_1 = personal_data.SellLimitOrder(trader_inst)
            chained_order_2 = personal_data.SellLimitOrder(trader_inst)
            chained_order_3 = personal_data.SellLimitOrder(trader_inst)
            trailing_profile_1 = personal_data.FilledTakeProfitTrailingProfile(
                [
                    personal_data.TrailingPriceStep(price, price, True)
                    for price in (10000, 12000, 13000)
                ]
            )
            trailing_profile_2 = personal_data.FilledTakeProfitTrailingProfile(
                [
                    personal_data.TrailingPriceStep(price, price, False)
                    for price in (2222, 13000)
                ]
            )
            cancel_policy = personal_data.create_cancel_policy(
                personal_data.ChainedOrderFillingPriceOrderCancelPolicy.__name__,
            )
            # Parent: live exchange id; chained: still untriggered (exchange_id cleared after update).
            common_update = {
                "symbol": _DEFAULT_SYMBOL,
                "current_price": decimal.Decimal("70"),
                "quantity": decimal.Decimal("10"),
                "price": decimal.Decimal("70"),
                "timestamp": _TEST_TIMESTAMP.timestamp(),
            }
            parent_order.update(
                **common_update,
                order_type=TraderOrderType.BUY_LIMIT,
                order_id=self.PARENT_ORDER_ID,
                exchange_order_id=self.PARENT_EXCHANGE_ID,
            )
            parent_order.update(cancel_policy=cancel_policy)
            for chained_order, trailing_profile, order_type in (
                (chained_order_1, trailing_profile_1, TraderOrderType.SELL_LIMIT),
                (chained_order_2, trailing_profile_2, TraderOrderType.SELL_LIMIT),
                (chained_order_3, None, TraderOrderType.SELL_LIMIT),
            ):
                chained_order.update(
                    **common_update,
                    order_type=order_type,
                    trailing_profile=trailing_profile,
                )
                chained_order.exchange_order_id = None
            chained_order_1.add_to_order_group(group_1)
            chained_order_2.add_to_order_group(group_1)
            chained_order_3.add_to_order_group(group_2)
            # parent → two first-level chained; first chained → one nested chained.
            await chained_order_1.set_as_chained_order(parent_order, False, {}, False)
            await chained_order_2.set_as_chained_order(parent_order, True, {"plop_1": True}, False)
            parent_order.add_chained_order(chained_order_1)
            parent_order.add_chained_order(chained_order_2)
            await chained_order_3.set_as_chained_order(chained_order_1, False, {}, False)
            chained_order_1.add_chained_order(chained_order_3)

            # Serialize like account state persistence (storage layout, not raw to_dict).
            formatted = orders_storage._format_order(parent_order, exchange_manager)
            protocol_order = orders_protocol.to_protocol_order(formatted)

            # Parent + optional exchange_id; chained TPs keep None until placed on exchange.
            assert protocol_order.id == self.PARENT_ORDER_ID
            assert protocol_order.exchange_id == self.PARENT_EXCHANGE_ID
            assert protocol_order.cancel_policy is not None
            assert (
                protocol_order.cancel_policy.type
                == protocol_models.CancelPolicyType.CHAINEDORDERFILLINGPRICEORDERCANCELPOLICY
            )
            assert protocol_order.chained_orders is not None
            assert len(protocol_order.chained_orders) == 2
            first_chained = protocol_order.chained_orders[0]
            second_chained = protocol_order.chained_orders[1]
            assert first_chained.exchange_id is None
            assert second_chained.exchange_id is None
            assert first_chained.order_group is not None
            assert first_chained.order_group.type == protocol_models.OrderGroupType.ONECANCELSTHEOTHERORDERGROUP
            assert first_chained.order_group.active_order_swap_strategy is not None
            assert first_chained.order_group.active_order_swap_strategy.timeout == 123
            assert (
                first_chained.order_group.active_order_swap_strategy.trigger_price_configuration
                == trading_enums.ActiveOrderSwapTriggerPriceConfiguration.FILLING_PRICE.value
            )
            assert first_chained.trailing_profile is not None
            assert second_chained.trailing_profile is not None
            assert first_chained.chained_orders is not None
            assert len(first_chained.chained_orders) == 1
            nested = first_chained.chained_orders[0]
            assert nested.exchange_id is None
            assert nested.order_group is not None
            assert nested.order_group.type == protocol_models.OrderGroupType.ONECANCELSTHEOTHERORDERGROUP
            assert nested.chained_orders is None or len(nested.chained_orders) == 0

            # Dump must still satisfy the generated protocol Order model.
            round_trip = protocol_models.Order.model_validate(protocol_order.model_dump())
            assert round_trip.exchange_id == self.PARENT_EXCHANGE_ID
            assert round_trip.chained_orders is not None
            assert round_trip.chained_orders[0].exchange_id is None
            assert (
                round_trip.chained_orders[0].order_group.active_order_swap_strategy.trigger_price_configuration
                == trading_enums.ActiveOrderSwapTriggerPriceConfiguration.FILLING_PRICE.value
            )
        finally:
            await self._stop(exchange_manager)