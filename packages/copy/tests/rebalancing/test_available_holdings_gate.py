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
    exchange_interface.portfolio.reference_market = "USDT"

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
        with mock.patch.object(planner.logger, "info") as info_mock:
            assert planner.should_use_available_holdings_for_ratios() is True
        info_mock.assert_not_called()


class TestCollectFreeHoldingsDetails:
    def test_returns_empty_when_option_disabled(self):
        planner = _planner(
            use_available=False,
            portfolio_totals={"USDT": decimal.Decimal("400"), "BTC": decimal.Decimal("1")},
            portfolio_available={"USDT": decimal.Decimal("100"), "BTC": decimal.Decimal("1")},
        )
        assert planner._collect_free_holdings_details() == []

    def test_returns_empty_when_no_significant_lock(self):
        planner = _planner(
            use_available=True,
            portfolio_totals={"USDT": decimal.Decimal("100"), "BTC": decimal.Decimal("1")},
            portfolio_available={"USDT": decimal.Decimal("99"), "BTC": decimal.Decimal("1")},
        )
        assert planner._collect_free_holdings_details() == []

    def test_returns_usdt_row_when_traded_asset_locked(self):
        planner = _planner(
            use_available=True,
            portfolio_totals={"USDT": decimal.Decimal("400"), "BTC": decimal.Decimal("1")},
            portfolio_available={"USDT": decimal.Decimal("100"), "BTC": decimal.Decimal("1")},
        )
        assert planner._collect_free_holdings_details() == [
            (
                "USDT",
                decimal.Decimal("100"),
                decimal.Decimal("400"),
                decimal.Decimal("0.25"),
            ),
        ]


class TestFormatFreeHoldingsSummaries:
    def test_formats_usdt_free_holdings_row(self):
        details = [
            (
                "USDT",
                decimal.Decimal("100"),
                decimal.Decimal("400"),
                decimal.Decimal("0.25"),
            ),
        ]
        assert (
            base_rebalance_actions_planner_module.BaseRebalanceActionsPlanner._format_free_holdings_summaries(
                details
            )
            == "USDT 100.00000000/400.00000000 (25.00% free)"
        )


class TestGetRebalanceDetailsLogsFreeHoldingsOnce:
    def test_logs_free_holdings_message_once_with_multiple_targeted_coins(self):
        planner = _planner(
            use_available=True,
            portfolio_totals={"USDT": decimal.Decimal("400"), "BTC": decimal.Decimal("1")},
            portfolio_available={"USDT": decimal.Decimal("100"), "BTC": decimal.Decimal("1")},
        )
        planner.targeted_coins = ["BTC", "USDT"]
        planner.ratio_per_asset = {
            "BTC": {rebalancer_enums.DistributionKeys.NAME: "BTC", rebalancer_enums.DistributionKeys.VALUE: 50},
            "USDT": {rebalancer_enums.DistributionKeys.NAME: "USDT", rebalancer_enums.DistributionKeys.VALUE: 50},
        }
        planner.total_ratio_per_asset = decimal.Decimal("100")
        planner._exchange_interface.portfolio.get_holdings_ratio.return_value = decimal.Decimal("0.5")

        with mock.patch.object(planner.logger, "info") as info_mock:
            planner.get_rebalance_details()

        free_holdings_logs = [
            call
            for call in info_mock.call_args_list
            if "free holdings (not locked)" in call[0][0]
        ]
        assert len(free_holdings_logs) == 1
        assert "USDT 100.00000000/400.00000000 (25.00% free)" in free_holdings_logs[0][0][0]