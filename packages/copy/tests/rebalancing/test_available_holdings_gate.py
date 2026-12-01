#  This file is part of OctoBot (https://github.com/Drakkar-Software/OctoBot)
#  Copyright (c) 2025 Drakkar-Software, All rights reserved.
import decimal
import mock
import pytest

import octobot_commons.symbols.symbol_util as symbol_util
import octobot_copy.rebalancing.planner.base_rebalance_actions_planner as base_rebalance_actions_planner_module
import octobot_copy.rebalancing.rebalancing_client_interface as rebalancing_client_interface
import octobot_copy.enums as rebalancer_enums


def _rebalancing_client(use_available: bool) -> rebalancing_client_interface.RebalancingClientInterface:
    return rebalancing_client_interface.RebalancingClientInterface(
        client_name="test",
        min_order_size_margin=decimal.Decimal("2"),
        rebalance_trigger_min_ratio=decimal.Decimal("0.02"),
        quote_asset_rebalance_ratio_threshold=decimal.Decimal("0.1"),
        reference_market_ratio=decimal.Decimal("1"),
        sell_untargeted_traded_coins=True,
        synchronization_policy=rebalancer_enums.SynchronizationPolicy.SELL_REMOVED_INDEX_COINS_AS_SOON_AS_POSSIBLE,
        allow_skip_asset=False,
        can_include_assets_in_open_orders_in_holdings_ratio=False,
        use_available_holdings_in_holdings_ratio=use_available,
        raise_all_order_errors=False,
        get_config=lambda: {},
        get_previous_config=lambda: None,
        get_historical_configs=lambda _ft, _tt: [],
        get_ideal_distribution=lambda _config: None,
    )


def _planner(
    *,
    use_available: bool,
    portfolio_totals: dict[str, decimal.Decimal],
    portfolio_available: dict[str, decimal.Decimal],
) -> base_rebalance_actions_planner_module.BaseRebalanceActionsPlanner:
    exchange_interface = mock.MagicMock()
    exchange_interface.exchange_name = "test"
    exchange_interface.market.get_traded_symbols.return_value = [
        symbol_util.parse_symbol("BTC/USDT"),
    ]

    def get_total(asset: str) -> decimal.Decimal:
        return portfolio_totals.get(asset, decimal.Decimal("0"))

    def get_available(asset: str) -> decimal.Decimal:
        return portfolio_available.get(asset, decimal.Decimal("0"))

    exchange_interface.portfolio.get_currency_portfolio_total.side_effect = get_total
    exchange_interface.portfolio.get_currency_portfolio_available.side_effect = get_available

    return base_rebalance_actions_planner_module.BaseRebalanceActionsPlanner(
        exchange_interface,
        _rebalancing_client(use_available),
    )


class TestShouldUseAvailableHoldingsForRatios:
    def test_returns_false_when_option_disabled(self):
        planner = _planner(
            use_available=False,
            portfolio_totals={"USDT": decimal.Decimal("400"), "BTC": decimal.Decimal("1")},
            portfolio_available={"USDT": decimal.Decimal("100"), "BTC": decimal.Decimal("1")},
        )
        assert planner.should_use_available_holdings_for_ratios() is False

    def test_returns_false_when_no_significant_lock(self):
        planner = _planner(
            use_available=True,
            portfolio_totals={"USDT": decimal.Decimal("100"), "BTC": decimal.Decimal("1")},
            portfolio_available={"USDT": decimal.Decimal("99"), "BTC": decimal.Decimal("1")},
        )
        assert planner.should_use_available_holdings_for_ratios() is False

    def test_returns_true_when_traded_asset_locked_at_least_two_percent(self):
        planner = _planner(
            use_available=True,
            portfolio_totals={"USDT": decimal.Decimal("400"), "BTC": decimal.Decimal("1")},
            portfolio_available={"USDT": decimal.Decimal("100"), "BTC": decimal.Decimal("1")},
        )
        assert planner.should_use_available_holdings_for_ratios() is True