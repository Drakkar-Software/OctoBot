import decimal
import json

import mock
import pytest

import octobot_commons.constants as commons_constants
import octobot_flow.enums as flow_enums
import octobot_flow.jobs
import octobot_flow.repositories.exchange.portfolio_repository as portfolio_repository_module

import tests.functionnal_tests as functionnal_tests
from tests.functionnal_tests import automation_state_dict, resolved_actions

import octobot_copy.enums as rebalancer_enums

LOCKED_QUOTE_DELTA = decimal.Decimal("300")
QUOTE_ASSET = "USDT"

INDEX_CONTENT_50_50 = [
    {rebalancer_enums.DistributionKeys.NAME: "BTC", rebalancer_enums.DistributionKeys.VALUE: 50},
    {rebalancer_enums.DistributionKeys.NAME: "USDT", rebalancer_enums.DistributionKeys.VALUE: 50},
]


def _portfolio_holdings_total(portfolio_element: dict) -> decimal.Decimal:
    raw_total = portfolio_element.get(
        commons_constants.PORTFOLIO_TOTAL,
        portfolio_element.get("total"),
    )
    return decimal.Decimal(str(raw_total))


def _portfolio_holdings_available(portfolio_element: dict) -> decimal.Decimal:
    raw_available = portfolio_element.get(
        commons_constants.PORTFOLIO_AVAILABLE,
        portfolio_element.get("available"),
    )
    if raw_available is None:
        return _portfolio_holdings_total(portfolio_element)
    return decimal.Decimal(str(raw_available))


def _forced_portfolio_config_with_locked_quote(portfolio_content: dict, **_) -> dict:
    portfolio_config = {}
    for asset, portfolio_element in portfolio_content.items():
        total = _portfolio_holdings_total(portfolio_element)
        available = _portfolio_holdings_available(portfolio_element)
        if asset == QUOTE_ASSET:
            free_amount = available if available < total else total - LOCKED_QUOTE_DELTA
            portfolio_config[asset] = {
                commons_constants.PORTFOLIO_AVAILABLE: free_amount,
                commons_constants.PORTFOLIO_TOTAL: free_amount + LOCKED_QUOTE_DELTA,
            }
        else:
            portfolio_config[asset] = {
                commons_constants.PORTFOLIO_AVAILABLE: available,
                commons_constants.PORTFOLIO_TOTAL: total,
            }
    return portfolio_config


def _index_trading_mode_action(dependency_action: dict) -> dict:
    return {
        "id": "action_1",
        "dsl_script": (
            f"index_trading_mode(index_content={json.dumps(INDEX_CONTENT_50_50)}, "
            f"rebalance_trigger_min_percent=2)"
        ),
        "dependencies": [{"action_id": dependency_action["id"]}],
    }


def _portfolio_content_from_dump(automation_dump: dict) -> dict:
    return automation_dump["automation"]["exchange_account_elements"]["portfolio"]["content"]


def _filled_trade_count(automation_dump: dict) -> int:
    trades_node = automation_dump["automation"]["exchange_account_elements"].get("trades", [])
    if isinstance(trades_node, dict):
        trades = trades_node.get("content", [])
    else:
        trades = trades_node
    return len(trades)


@pytest.fixture
def locked_quote_init_action():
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
                            QUOTE_ASSET: {
                                "available": 120.0,
                                "total": 420.0,
                            },
                            "BTC": {
                                "available": 0.001,
                                "total": 0.001,
                            },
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
                    "unit": QUOTE_ASSET,
                },
            },
        },
    }


@pytest.mark.asyncio
async def test_index_second_run_does_not_retrigger_rebalance_with_locked_quote(locked_quote_init_action: dict):
    all_actions = [locked_quote_init_action, _index_trading_mode_action(locked_quote_init_action)]
    automation_state = automation_state_dict(resolved_actions(all_actions))

    with mock.patch.object(
        portfolio_repository_module.PortfolioRepository,
        "forced_portfolio_config_from_content",
        side_effect=_forced_portfolio_config_with_locked_quote,
    ) as forced_portfolio_config_mock:
        async with octobot_flow.jobs.AutomationJob(automation_state, [], [], {}) as automation_job:
            await automation_job.run()
        after_init_dump = automation_job.dump()

        async with octobot_flow.jobs.AutomationJob(after_init_dump, [], [], {}) as automation_job:
            await automation_job.run()
        after_first_index_dump = automation_job.dump()
        first_portfolio = _portfolio_content_from_dump(after_first_index_dump)
        first_trade_count = _filled_trade_count(after_first_index_dump)

        async with octobot_flow.jobs.AutomationJob(after_first_index_dump, [], [], {}) as automation_job:
            await automation_job.run()
        after_second_index_dump = automation_job.dump()
        second_portfolio = _portfolio_content_from_dump(after_second_index_dump)

    init_quote = _portfolio_content_from_dump(after_init_dump)[QUOTE_ASSET]
    assert float(init_quote["total"]) - float(init_quote["available"]) >= float(LOCKED_QUOTE_DELTA) - 1

    assert first_portfolio != _portfolio_content_from_dump(after_init_dump)
    assert second_portfolio == first_portfolio
    assert _filled_trade_count(after_second_index_dump) == first_trade_count
    assert forced_portfolio_config_mock.call_count >= 2