import decimal

import mock
import pytest

import octobot_copy.enums as copy_enums
import octobot_trading.enums as trading_enums
import octobot_trading.constants as trading_constants
import octobot_copy.rebalancing.rebalancer.spot_rebalancer as spot_rebalancer


def _eligible_details() -> dict:
    return {
        copy_enums.RebalanceDetails.FORCED_REBALANCE.value: False,
        copy_enums.RebalanceDetails.REMOVE.value: False,
        copy_enums.RebalanceDetails.ADD.value: False,
        copy_enums.RebalanceDetails.SWAP.value: False,
    }


def _build_rebalancer(btc_available: decimal.Decimal, btc_total: decimal.Decimal):
    exchange_interface = mock.Mock()
    exchange_interface.portfolio.reference_market = "USDT"
    exchange_interface.portfolio.get_currency_portfolio_available = mock.Mock(
        side_effect=lambda asset, **kwargs: (
            btc_available if asset == "BTC" else decimal.Decimal("1000")
        )
    )
    exchange_interface.market.get_up_to_date_price = mock.AsyncMock(return_value=decimal.Decimal("1000"))
    exchange_interface.orders._exchange_manager = mock.Mock()
    exchange_interface.orders.check_and_adapt_order_details_if_necessary = mock.Mock(
        return_value=(decimal.Decimal("3"), mock.Mock())
    )
    exchange_interface.orders.get_pre_order_data = mock.AsyncMock(
        return_value=(
            btc_available,
            decimal.Decimal("5000"),
            mock.Mock(),
            decimal.Decimal("1000"),
            mock.Mock(),
        )
    )
    exchange_interface.orders.wait_for_orders_to_fill_and_ensure_portfolio_sync = mock.AsyncMock()
    exchange_interface.market.is_market_open_for_order_type = mock.Mock(return_value=True)

    planner = mock.Mock()
    planner.client = mock.Mock()
    planner.client.reference_market_ratio = trading_constants.ONE
    planner.client.can_include_assets_in_open_orders_in_holdings_ratio = False
    planner.client.raise_all_order_errors = False
    planner.targeted_coins = ["BTC", "USDT"]
    planner.get_target_ratio = mock.Mock(return_value=decimal.Decimal("0.7"))

    rebalancer = spot_rebalancer.SpotRebalancer(
        exchange_interface,
        planner,
        {"BTC/USDT": decimal.Decimal("1000")},
    )
    rebalancer._get_traded_assets_holdings_value = mock.Mock(
        return_value=btc_total * decimal.Decimal("1000") + decimal.Decimal("3000")
    )
    rebalancer._get_pending_open_quantity = mock.Mock(return_value=trading_constants.ZERO)
    rebalancer._pre_cancel_conflicting_orders = mock.AsyncMock()
    return rebalancer


class TestSpotEfficientRebalanceLockedBaseDirection:
    @pytest.mark.asyncio
    async def test_locked_base_overweight_on_total_attempts_buy(self):
        rebalancer = _build_rebalancer(
            btc_available=decimal.Decimal("4"),
            btc_total=decimal.Decimal("10"),
        )
        with (
            mock.patch.object(rebalancer, "_buy_coin", mock.AsyncMock(return_value=["buy_order"])) as buy_mock,
            mock.patch(
                "octobot_copy.rebalancing.rebalancer.spot_rebalancer.modes_util.convert_asset_to_target_asset",
                mock.AsyncMock(return_value=["sell_order"]),
            ) as sell_mock,
        ):
            result = await rebalancer.try_efficient_spot_rebalance(_eligible_details(), None)

        assert result == ["buy_order"]
        buy_mock.assert_called_once()
        sell_mock.assert_not_called()

    @pytest.mark.asyncio
    async def test_available_equals_total_overweight_attempts_sell(self):
        rebalancer = _build_rebalancer(
            btc_available=decimal.Decimal("10"),
            btc_total=decimal.Decimal("10"),
        )
        with (
            mock.patch.object(rebalancer, "_buy_coin", mock.AsyncMock(return_value=["buy_order"])) as buy_mock,
            mock.patch(
                "octobot_copy.rebalancing.rebalancer.spot_rebalancer.modes_util.convert_asset_to_target_asset",
                mock.AsyncMock(return_value=["sell_order"]),
            ) as sell_mock,
        ):
            result = await rebalancer.try_efficient_spot_rebalance(_eligible_details(), None)

        assert result == ["sell_order"]
        sell_mock.assert_called_once()
        buy_mock.assert_not_called()