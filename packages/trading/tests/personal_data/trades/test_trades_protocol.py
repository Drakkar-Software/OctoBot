import datetime
import json

import pytest
from octobot_commons.tests.test_config import load_test_config

import octobot_protocol.models as protocol_models
import octobot_trading.enums as enums
import octobot_trading.personal_data.orders.order_factory as order_factory
import octobot_trading.personal_data.trades.protocol as trades_protocol
from octobot_trading.api.exchange import cancel_ccxt_throttle_task
from octobot_trading.enums import OrderStatus
from octobot_trading.exchanges.exchange_manager import ExchangeManager
from octobot_trading.exchanges.traders.trader_simulator import TraderSimulator
from octobot_trading.personal_data.trades import create_trade_from_order

_LIMIT_RAW_ORDER = json.loads(
    """
    {
        "id": "local-trade-order-1",
        "exchange_id": "exchange-order-1",
        "datetime": "2017-08-17 12:42:48.000",
        "timestamp": 1502962946.216,
        "lastTradeTimestamp": 1502962956.216,
        "status": "open",
        "symbol": "BTC/USDT",
        "type": "limit",
        "side": "sell",
        "price": 7684,
        "amount": 1.5,
        "filled": 1.1,
        "remaining": 0.4,
        "cost": 0.076094524,
        "trades": [],
        "fee": {
            "currency": "BTC",
            "cost": 0.0009,
            "rate": 0.002
        },
        "info": {}
    }
    """
)

_EXCHANGE_TRADE_ID = "exchange-trade-1"


def _exchange_trade_dict(
    *,
    fee: dict | None = None,
) -> dict:
    order_columns = enums.ExchangeConstantsOrderColumns
    trade_dict = {
        order_columns.ID.value: "local-1",
        order_columns.EXCHANGE_TRADE_ID.value: "exchange-1",
        order_columns.SYMBOL.value: "BTC/USDT",
        order_columns.TYPE.value: enums.TradeOrderType.LIMIT,
        order_columns.SIDE.value: enums.TradeOrderSide.BUY,
        order_columns.AMOUNT.value: 1.0,
        order_columns.PRICE.value: 40000.0,
        order_columns.STATUS.value: enums.OrderStatus.FILLED,
        order_columns.TIMESTAMP.value: 1700000000.0,
    }
    if fee is not None:
        trade_dict[order_columns.FEE.value] = fee
    return trade_dict


class TestToProtocolTradeFee:
    def test_fee_absent(self):
        trade = trades_protocol.to_protocol_trade(_exchange_trade_dict())
        assert trade.fee is None

    def test_fee_present(self):
        fee_dict = {
            enums.FeePropertyColumns.CURRENCY.value: "BTC",
            enums.FeePropertyColumns.COST.value: 0.001,
        }
        trade = trades_protocol.to_protocol_trade(_exchange_trade_dict(fee=fee_dict))
        assert trade.fee is not None
        assert trade.fee.currency == "BTC"
        assert trade.fee.amount == 0.001

    def test_fee_round_trip(self):
        fee_dict = {
            enums.FeePropertyColumns.CURRENCY.value: "USDT",
            enums.FeePropertyColumns.COST.value: 10,
        }
        trade = trades_protocol.to_protocol_trade(_exchange_trade_dict(fee=fee_dict))
        trade_dict = trades_protocol.exchange_columns_dict_from_protocol_trade(trade)
        assert trade_dict[enums.ExchangeConstantsOrderColumns.FEE.value] == fee_dict

    def test_exchange_columns_dict_without_fee(self):
        trade = protocol_models.Trade(
            id="local-1",
            trade_id="exchange-1",
            type=protocol_models.OrderType.LIMIT,
            symbol="BTC/USDT",
            side=protocol_models.Side.BUY,
            quantity=1.0,
            price=40000.0,
            status=protocol_models.OrderStatus.FILLED,
            executed_at=datetime.datetime.fromtimestamp(1700000000.0, tz=datetime.timezone.utc),
        )
        trade_dict = trades_protocol.exchange_columns_dict_from_protocol_trade(trade)
        assert enums.ExchangeConstantsOrderColumns.FEE.value not in trade_dict


@pytest.mark.asyncio
class TestToProtocolTradeFromRealTrade:
    """Real Trade objects: trade.to_dict() → to_protocol_trade (account persist path)."""

    EXCHANGE_MANAGER_NAME = "binanceus"

    @staticmethod
    async def _init_exchange_and_trader():
        config = load_test_config()
        exchange_manager = ExchangeManager(config, TestToProtocolTradeFromRealTrade.EXCHANGE_MANAGER_NAME)
        await exchange_manager.initialize(exchange_config_by_exchange=None)
        trader = TraderSimulator(config, exchange_manager)
        await trader.initialize()
        return exchange_manager, trader

    @staticmethod
    async def _stop(exchange_manager):
        cancel_ccxt_throttle_task()
        await exchange_manager.stop()

    @staticmethod
    def _build_filled_limit_trade(trader, *, exchange_trade_id: str | None):
        order = order_factory.create_order_instance_from_raw(trader, _LIMIT_RAW_ORDER)
        kwargs = {"close_status": OrderStatus.FILLED, "executed_time": 1502962956.216}
        if exchange_trade_id is not None:
            kwargs["exchange_trade_id"] = exchange_trade_id
        return create_trade_from_order(order, **kwargs)

    async def test_to_protocol_trade_serializes_real_trade_with_fee_and_exchange_trade_id(self):
        exchange_manager, trader = await self._init_exchange_and_trader()
        try:
            trade = self._build_filled_limit_trade(
                trader, exchange_trade_id=_EXCHANGE_TRADE_ID,
            )
            trade_dict = trade.to_dict()
            protocol_trade = trades_protocol.to_protocol_trade(trade_dict)

            assert protocol_trade.id == trade.trade_id
            assert protocol_trade.trade_id == _EXCHANGE_TRADE_ID
            assert protocol_trade.symbol == trade_dict[enums.ExchangeConstantsOrderColumns.SYMBOL.value]
            assert protocol_trade.side == trade_dict[enums.ExchangeConstantsOrderColumns.SIDE.value]
            assert protocol_trade.type == trade_dict[enums.ExchangeConstantsOrderColumns.TYPE.value]
            assert protocol_trade.quantity == float(
                trade_dict[enums.ExchangeConstantsOrderColumns.AMOUNT.value]
            )
            assert protocol_trade.price == float(
                trade_dict[enums.ExchangeConstantsOrderColumns.PRICE.value]
            )
            assert protocol_trade.status == trade_dict[enums.ExchangeConstantsOrderColumns.STATUS.value]
            assert protocol_trade.fee is not None
            assert protocol_trade.fee.currency == "BTC"
            assert protocol_trade.fee.amount == 0.0009
            assert protocol_trade.executed_at.tzinfo is not None

            round_trip = protocol_models.Trade.model_validate(protocol_trade.model_dump())
            assert round_trip.id == trade.trade_id
            assert round_trip.trade_id == _EXCHANGE_TRADE_ID
            assert round_trip.fee is not None
            assert round_trip.fee.currency == "BTC"
            assert round_trip.fee.amount == 0.0009
        finally:
            await self._stop(exchange_manager)

    async def test_to_protocol_trade_when_exchange_trade_id_missing_uses_local_id(self):
        exchange_manager, trader = await self._init_exchange_and_trader()
        try:
            trade = self._build_filled_limit_trade(trader, exchange_trade_id=None)
            protocol_trade = trades_protocol.to_protocol_trade(trade.to_dict())

            local_id = str(trade.trade_id)
            assert protocol_trade.id == local_id
            assert protocol_trade.trade_id == local_id

            round_trip = protocol_models.Trade.model_validate(protocol_trade.model_dump())
            assert round_trip.id == local_id
            assert round_trip.trade_id == local_id
        finally:
            await self._stop(exchange_manager)
