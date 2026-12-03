#  This file is part of OctoBot (https://github.com/Drakkar-Software/OctoBot)
#  Copyright (c) 2025 Drakkar-Software, All rights reserved.
#
# Regression: after a grid create left stored limits as pending_creation, the next automation
# fetch must promote status via update_enriched_order so grid ensure sees the full ladder (Bug B).
#
import decimal

import mock
import pytest

import octobot_flow.jobs
import octobot_flow.repositories.exchange
import octobot_trading.constants as trading_constants
import octobot_trading.enums as trading_enums

import tests.functionnal_tests as functionnal_tests
from tests.functionnal_tests import automation_state_dict, d_order_price, resolved_actions

import octobot_flow.enums as flow_enums

import tests.functionnal_tests.trading_modes_actions.simulator.test_grid_trading_mode_action as grid_test


@pytest.fixture
def init_action():
    return {
        "id": "action_init",
        "action": flow_enums.ActionType.APPLY_CONFIGURATION.value,
        "config": {
            "automation": {
                "metadata": {
                    "automation_id": "automation_1",
                },
                "exchange_account_elements": {
                    "portfolio": {
                        "content": {
                            "USDC": {
                                "available": 1000.0,
                                "total": 1000.0,
                            }
                        },
                    },
                },
            },
            "exchange_account_details": {
                "exchange_details": {
                    "internal_name": functionnal_tests.EXCHANGE_INTERNAL_NAME,
                },
                "auth_details": {},
                "portfolio": {
                    "unit": "USDC",
                },
            },
        },
    }


def _btc_usdc_limit_open_orders_from_dump(automation_dump: dict) -> list[dict]:
    price_col = trading_enums.ExchangeConstantsOrderColumns.PRICE.value
    type_col = trading_enums.ExchangeConstantsOrderColumns.TYPE.value
    sym_col = trading_enums.ExchangeConstantsOrderColumns.SYMBOL.value
    limit_type = trading_enums.TradeOrderType.LIMIT.value
    wrapped_orders = automation_dump["automation"]["exchange_account_elements"]["orders"]["open_orders"]
    return sorted(
        [
            wrapped_order[trading_constants.STORAGE_ORIGIN_VALUE]
            for wrapped_order in wrapped_orders
            if wrapped_order[trading_constants.STORAGE_ORIGIN_VALUE].get(sym_col) == "BTC/USDC"
            and wrapped_order[trading_constants.STORAGE_ORIGIN_VALUE].get(type_col) == limit_type
        ],
        key=lambda order: order[price_col],
    )


def _seed_pending_creation_status(automation_dump: dict) -> None:
    # Simulator grid dump usually has open status; mimic Kraken auto-sync-off desync.
    status_col = trading_enums.ExchangeConstantsOrderColumns.STATUS.value
    pending_status = trading_enums.OrderStatus.PENDING_CREATION.value
    limit_type = trading_enums.TradeOrderType.LIMIT.value
    type_col = trading_enums.ExchangeConstantsOrderColumns.TYPE.value
    for wrapped_order in automation_dump["automation"]["exchange_account_elements"]["orders"]["open_orders"]:
        origin = wrapped_order[trading_constants.STORAGE_ORIGIN_VALUE]
        if origin.get(type_col) != limit_type:
            continue
        origin[status_col] = pending_status


def _exchange_fetch_dicts_for_open_limits(limit_origins: list[dict]) -> list[dict]:
    # Payload for OrdersRepository.fetch_open_orders patch on the second automation run.
    status_col = trading_enums.ExchangeConstantsOrderColumns.STATUS.value
    open_status = trading_enums.OrderStatus.OPEN.value
    return [
        {
            **origin,
            status_col: open_status,
        }
        for origin in limit_origins
    ]


@pytest.mark.asyncio
async def test_grid_second_run_promotes_pending_creation_after_open_orders_fetch(init_action: dict):
    # Exchange I/O patches only; merge, orders_manager, and grid mode run unmocked.
    patched_fetch_tickers = grid_test.tickers_repository_fetch_tickers_btc_usdc_close_override(
        lambda: grid_test._FIXED_BTC_USDC_CLOSE
    )
    patched_fetch_ohlcv = grid_test.fetch_ohlcv_side_effect_for_close_price(lambda: grid_test._FIXED_BTC_USDC_CLOSE)
    run2_open_orders_fetch_payload: list[dict] | None = None
    original_fetch_open_orders = octobot_flow.repositories.exchange.OrdersRepository.fetch_open_orders

    async def patched_fetch_open_orders(self, symbols):
        if run2_open_orders_fetch_payload is not None:
            return run2_open_orders_fetch_payload
        return await original_fetch_open_orders(self, symbols)

    with (
        mock.patch.object(
            octobot_flow.repositories.exchange.TickersRepository,
            "fetch_tickers",
            new=patched_fetch_tickers,
        ),
        mock.patch.object(
            octobot_flow.repositories.exchange.OhlcvRepository,
            "fetch_ohlcv",
            side_effect=patched_fetch_ohlcv,
        ),
        mock.patch.object(
            octobot_flow.repositories.exchange.OrdersRepository,
            "fetch_open_orders",
            patched_fetch_open_orders,
        ),
    ):
        all_actions = [init_action, grid_test.grid_trading_mode_action(init_action)]
        automation_state = automation_state_dict(resolved_actions(all_actions))

        # Step 1: init then first grid run — build 2×2 BTC/USDC ladder on simulator.
        async with octobot_flow.jobs.AutomationJob(automation_state, [], [], {}) as automation_job:
            await automation_job.run()
        after_init_dump = automation_job.dump()

        async with octobot_flow.jobs.AutomationJob(after_init_dump, [], [], {}) as automation_job:
            await automation_job.run()
        after_grid_dump = automation_job.dump()

        limits_after_grid = _btc_usdc_limit_open_orders_from_dump(after_grid_dump)
        assert len(limits_after_grid) == 4
        ref_prices = [d_order_price(order[trading_enums.ExchangeConstantsOrderColumns.PRICE.value]) for order in limits_after_grid]

        # Step 2: corrupt persisted status; run 2 exchange fetch returns same limits as open.
        _seed_pending_creation_status(after_grid_dump)
        run2_open_orders_fetch_payload = _exchange_fetch_dicts_for_open_limits(limits_after_grid)

        async with octobot_flow.jobs.AutomationJob(after_grid_dump, [], [], {}) as automation_job:
            await automation_job.run()
        after_second_run_dump = automation_job.dump()

    # Step 3: merge + grid ensure must see OPEN ladder, not recreate missing orders.
    for action in automation_job.automation_state.automation.actions_dag.actions:
        if action.id == "action_1":
            assert action.error_status == octobot_flow.enums.ActionErrorStatus.NO_ERROR.value

    limits_after_second_run = _btc_usdc_limit_open_orders_from_dump(after_second_run_dump)
    assert len(limits_after_second_run) == 4
    status_col = trading_enums.ExchangeConstantsOrderColumns.STATUS.value
    open_status = trading_enums.OrderStatus.OPEN.value
    for order in limits_after_second_run:
        assert order[status_col] == open_status
    second_run_prices = [
        d_order_price(order[trading_enums.ExchangeConstantsOrderColumns.PRICE.value]) for order in limits_after_second_run
    ]
    assert second_run_prices == ref_prices

    portfolio_after_grid = after_grid_dump["automation"]["exchange_account_elements"]["portfolio"]["content"]
    portfolio_after_second = after_second_run_dump["automation"]["exchange_account_elements"]["portfolio"]["content"]
    assert decimal.Decimal(str(portfolio_after_second["BTC"]["available"])) == decimal.Decimal(
        str(portfolio_after_grid["BTC"]["available"])
    )
    assert decimal.Decimal(str(portfolio_after_second["USDC"]["available"])) == decimal.Decimal(
        str(portfolio_after_grid["USDC"]["available"])
    )