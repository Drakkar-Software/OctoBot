#  This file is part of OctoBot Node (https://github.com/Drakkar-Software/OctoBot-Node)
#  Copyright (c) 2025 Drakkar-Software, All rights reserved.
"""Shared helpers for grid and DCA simulator automation DBOS functional tests."""

from __future__ import annotations

import asyncio
import contextlib
import datetime
import json
import os
import time
import typing
import uuid

import pathlib

import dbos
import mock
import pytest

import octobot_sync.chain.evm as sync_evm_module
import octobot_sync.constants as sync_constants_module
import octobot_sync.server as sync_server_module
import octobot_sync.sync.collection_providers as collection_providers_module
import octobot_trading.enums as trading_enums_module

import octobot_node.constants as node_constants_module
import octobot_node.enums as node_enums_module
import octobot_node.scheduler
import octobot_node.scheduler.workflows
import octobot_node.scheduler.api as scheduler_api_module
import octobot_node.scheduler.tasks as scheduler_tasks_module
import octobot_node.scheduler.workflows.params as workflow_params_module
import octobot_node.scheduler.automations.automation_states_loader as automation_states_loader_module
import octobot_node.scheduler.workflows_util as workflows_util_module
import octobot_protocol.models as protocol_models_module

from . import exchange_account_elements_access as exchange_account_elements_access_module

# Passphrase for grid functional tests (WalletBackend requires length >= 8).
SIMULATOR_GRID_TEST_WALLET_PASSPHRASE = "simgridPW1!"

SIMULATOR_GRID_TEST_PRIVATE_KEY = (
    "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"
)
SIMULATOR_GRID_TEST_COMMUNITY_WALLET_ADDRESS = sync_evm_module.address_from_evm_key(
    SIMULATOR_GRID_TEST_PRIVATE_KEY
).lower()
SIMULATOR_GRID_TEST_COMMUNITY_USER_ID = sync_server_module.derive_user_id(
    SIMULATOR_GRID_TEST_PRIVATE_KEY
)

DEFAULT_WORKFLOW_POLL_INTERVAL_SECONDS = 0.5
DEFAULT_GRID_WORKFLOW_POLL_INTERVAL_SECONDS = DEFAULT_WORKFLOW_POLL_INTERVAL_SECONDS

INITIAL_PORTFOLIO_OPTIMIZATION_LOG_SUBSTRING = "Optimizing initial portfolio for trading mode"


def caplog_mentions_initial_portfolio_optimization(caplog) -> bool:
    return any(
        INITIAL_PORTFOLIO_OPTIMIZATION_LOG_SUBSTRING in record.getMessage()
        for record in caplog.records
    )


_XDIST_FUNCTIONAL_TIMEOUT_SCALE = 2.25


def functional_timeout_seconds(base_seconds: float) -> float:
    """Scale tight poll budgets when pytest-xdist runs concurrent heavy workers."""
    if os.getenv("PYTEST_XDIST_WORKER"):
        return base_seconds * _XDIST_FUNCTIONAL_TIMEOUT_SCALE
    return base_seconds


def seed_empty_account_trading_state(user_id: str, account_id: str) -> None:
    """
    Mirror CreateAccountActionExecutor: AccountTradingState must exist before
    automation iterations call persist_account_trading.
    Call inside auth mock context so encrypted storage can resolve wallet keys.
    """
    collection_providers_module.AccountTradingProvider.instance().save_state(
        user_id,
        account_id,
        protocol_models_module.AccountTradingState(
            version=sync_constants_module.USER_ACCOUNTS_TRADING_STATE_VERSION,
            account_trading=protocol_models_module.AccountTrading(
                updated_at=datetime.datetime.now(datetime.UTC),
            ),
        ),
    )


_FUNCTIONAL_PROTOCOL_ACCOUNT_TS = datetime.datetime(2026, 4, 1, 12, 0, 0, tzinfo=datetime.UTC)
SIMULATOR_FUNCTIONAL_STRATEGY_VERSION = "1.0.0"


def _functional_strategies_sequence(
    strategies: protocol_models_module.Strategy
    | typing.Sequence[protocol_models_module.Strategy],
) -> tuple[protocol_models_module.Strategy, ...]:
    if isinstance(strategies, protocol_models_module.Strategy):
        return (strategies,)
    return tuple(strategies)


def seed_functional_strategy_provider(
    *,
    base_folder: str | pathlib.Path,
    user_id: str,
    strategies: protocol_models_module.Strategy
    | typing.Sequence[protocol_models_module.Strategy],
) -> collection_providers_module.StrategyProvider:
    strategy_provider = collection_providers_module.StrategyProvider(
        base_folder=str(base_folder),
    )
    for strategy in _functional_strategies_sequence(strategies):
        strategy_provider.create_item(user_id, strategy)
    return strategy_provider


@contextlib.contextmanager
def use_seeded_functional_strategy_provider(
    *,
    base_folder: str | pathlib.Path,
    user_id: str,
    strategies: protocol_models_module.Strategy
    | typing.Sequence[protocol_models_module.Strategy],
) -> typing.Iterator[collection_providers_module.StrategyProvider]:
    """Seed strategies via create_item; requires CommunityAuthentication.instance mock."""
    strategy_provider = seed_functional_strategy_provider(
        base_folder=base_folder,
        user_id=user_id,
        strategies=strategies,
    )
    with mock.patch.object(
        collection_providers_module.StrategyProvider,
        "instance",
        return_value=strategy_provider,
    ):
        yield strategy_provider


def exchange_internal_name() -> str:
    return "binanceus"


def wrap_user_action_configuration(payload) -> protocol_models_module.UserActionConfiguration:
    return protocol_models_module.UserActionConfiguration.from_json(payload.to_json())


def protocol_exchange_config_for_grid_functional() -> protocol_models_module.ExchangeConfig:
    return protocol_models_module.ExchangeConfig(
        id="functional-test-exchange-config-id",
        name="binance-main",
        exchange=exchange_internal_name(),
        sandboxed=False,
    )


def protocol_exchange_account_for_grid_functional(
    *,
    usdc_total: float,
    remote_account_id: str,
) -> protocol_models_module.ExchangeAccount:
    return protocol_models_module.ExchangeAccount(
        account_type=protocol_models_module.AccountType.EXCHANGE,
        remote_account_id=remote_account_id,
        exchange_config_ids=["functional-test-exchange-config-id"],
    )


def protocol_account_for_functional(
    *,
    account_id: str,
    usdc_total: float,
    account_name: str = "Functional test account",
) -> protocol_models_module.Account:
    return protocol_models_module.Account(
        id=account_id,
        name=account_name,
        is_simulated=True,
        created_at=_FUNCTIONAL_PROTOCOL_ACCOUNT_TS,
        updated_at=_FUNCTIONAL_PROTOCOL_ACCOUNT_TS,
        assets=[
            protocol_models_module.DetailedAssetsForTradingType(
                trading_type=protocol_models_module.TradingType.SPOT,
                assets=[
                    protocol_models_module.DetailedAsset(
                        symbol="USDC",
                        total=usdc_total,
                        available=usdc_total,
                    )
                ],
            )
        ],
        specifics=protocol_models_module.AccountSpecifics(
            actual_instance=protocol_exchange_account_for_grid_functional(
                usdc_total=usdc_total,
                remote_account_id=account_id,
            ),
        ),
    )


def build_stop_user_action(
    *,
    automation_id: str,
    user_action_id: str,
    cancel_orders: bool = False,
) -> protocol_models_module.UserAction:
    payload = protocol_models_module.StopAutomationConfiguration(
        action_type=protocol_models_module.UserActionType.AUTOMATION_STOP,
        id=automation_id,
        cancel_orders=cancel_orders,
    )
    return protocol_models_module.UserAction(
        id=user_action_id,
        configuration=wrap_user_action_configuration(payload),
    )


def account_trading_open_orders_count(user_id: str, account_id: str) -> int:
    trading_state = collection_providers_module.AccountTradingProvider.instance().load_state(
        user_id,
        account_id,
    )
    account_trading = trading_state.account_trading
    if account_trading is None or account_trading.orders is None:
        return 0
    return len(account_trading.orders)


def assert_account_trading_has_no_open_orders(user_id: str, account_id: str) -> None:
    open_orders_count = account_trading_open_orders_count(user_id, account_id)
    assert open_orders_count == 0, (
        f"expected no open orders in AccountTrading for account {account_id!r}, "
        f"got {open_orders_count}"
    )


def unique_stop_user_action_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4()}"


def build_restart_user_action(
    *,
    automation_id: str,
    user_action_id: str,
) -> protocol_models_module.UserAction:
    payload = protocol_models_module.RestartAutomationConfiguration(
        action_type=protocol_models_module.UserActionType.AUTOMATION_RESTART,
        id=automation_id,
    )
    return protocol_models_module.UserAction(
        id=user_action_id,
        configuration=wrap_user_action_configuration(payload),
    )


def build_forced_trigger_signal_user_action(
    *,
    automation_id: str,
    user_action_id: str,
) -> protocol_models_module.UserAction:
    payload = protocol_models_module.SignalAutomationConfiguration(
        action_type=protocol_models_module.UserActionType.AUTOMATION_SIGNAL,
        automation_id=automation_id,
        signal_type=protocol_models_module.AutomationSignalType.FORCED_TRIGGER,
    )
    return protocol_models_module.UserAction(
        id=user_action_id,
        configuration=wrap_user_action_configuration(payload),
    )


def build_actions_signal_user_action(
    *,
    automation_id: str,
    user_action_id: str,
    signal_payload: typing.Any,
) -> protocol_models_module.UserAction:
    payload = protocol_models_module.SignalAutomationConfiguration(
        action_type=protocol_models_module.UserActionType.AUTOMATION_SIGNAL,
        automation_id=automation_id,
        signal_type=protocol_models_module.AutomationSignalType.ACTIONS,
        signal_payload=protocol_models_module.SignalAutomationConfigurationSignalPayload(
            actual_instance=signal_payload,
        ),
    )
    return protocol_models_module.UserAction(
        id=user_action_id,
        configuration=wrap_user_action_configuration(payload),
    )


def parse_automation_workflow_output(
    workflow_output: str,
) -> workflow_params_module.AutomationWorkflowOutput:
    payload = json.loads(workflow_output)
    return workflow_params_module.AutomationWorkflowOutput.from_dict(payload)


def job_description_dict_from_output(
    parsed: workflow_params_module.AutomationWorkflowOutput,
) -> dict[str, typing.Any]:
    assert isinstance(parsed.state, str)
    return json.loads(parsed.state)


def buy_sell_trade_counts_from_exchange_elements(
    exchange_account_elements: typing.Any,
) -> tuple[int, int, int]:
    resolved = exchange_account_elements_access_module.resolve_exchange_account_elements(
        exchange_account_elements,
    )
    if resolved is None:
        return 0, 0, 0

    open_orders = exchange_account_elements_access_module.open_orders_from_elements(resolved)
    side_key = trading_enums_module.ExchangeConstantsOrderColumns.SIDE.value
    buy_count = 0
    sell_count = 0
    for order_row in open_orders:
        if not isinstance(order_row, dict):
            raise TypeError(f"expected open order dict, got {type(order_row).__name__}")
        inner = exchange_account_elements_access_module.order_storage_payload(order_row)
        side = exchange_account_elements_access_module.normalize_order_column_value(
            exchange_account_elements_access_module.order_column_value(inner, side_key),
        )
        if side == trading_enums_module.TradeOrderSide.BUY.value:
            buy_count += 1
        elif side == trading_enums_module.TradeOrderSide.SELL.value:
            sell_count += 1

    trade_count = len(exchange_account_elements_access_module.trades_from_elements(resolved))
    return buy_count, sell_count, trade_count


def find_protocol_automation_state(
    automation_states: list[protocol_models_module.AutomationState],
    parent_workflow_id: str,
) -> typing.Optional[protocol_models_module.AutomationState]:
    normalized_id = parent_workflow_id[: node_constants_module.PARENT_WORKFLOW_ID_LENGTH]
    for automation in automation_states:
        if automation.id == normalized_id:
            return automation
    return None


async def load_protocol_automation_state_for_workflow(
    user_id: typing.Optional[str],
    workflow_row: dbos.WorkflowStatus,
) -> protocol_models_module.AutomationState:
    parent_id = workflow_row.workflow_id[: node_constants_module.PARENT_WORKFLOW_ID_LENGTH]
    automation_states = await scheduler_api_module.get_automation_states(user_id)
    automation_state = find_protocol_automation_state(automation_states, parent_id)
    if automation_state is None:
        seen_ids = [automation.id for automation in automation_states]
        raise AssertionError(
            f"No AutomationState entry for parent_workflow_id={parent_id!r}; "
            f"returned automation ids: {seen_ids!r}"
        )
    return automation_state


def _workflow_output_row_to_json_text(workflow_row: dbos.WorkflowStatus) -> str | None:
    # list_workflows_async populates workflow_status.output; production reads it directly
    # instead of retrieve_workflow_async().get_result(), which can be empty while status is SUCCESS.
    row_output = workflow_row.output
    if isinstance(row_output, str) and row_output:
        return row_output
    if isinstance(row_output, dict) and row_output:
        return json.dumps(row_output)
    parsed_output = workflows_util_module.parse_automation_workflow_output(workflow_row)
    if parsed_output is not None:
        return json.dumps(parsed_output.to_dict())
    return None


async def _resolve_success_output_text(
    scheduler: typing.Any,
    workflow_row: dbos.WorkflowStatus,
) -> str | None:
    result_text = _workflow_output_row_to_json_text(workflow_row)
    if result_text:
        return result_text
    workflow_handle = await scheduler.INSTANCE.retrieve_workflow_async(workflow_row.workflow_id)
    handle_result = await workflow_handle.get_result()
    if not handle_result:
        return None
    if isinstance(handle_result, str):
        return handle_result
    return json.dumps(handle_result)


async def _list_matching_automation_workflow_rows(
    scheduler: typing.Any,
    automation_id: str,
) -> list[dbos.WorkflowStatus]:
    # Third argument is SchedulerWorkflowNames (DBOS workflow name), not enqueue queue.
    workflow_rows = await scheduler._list_workflows(
        None,
        None,
        node_enums_module.SchedulerWorkflowNames.EXECUTE_AUTOMATION,
        load_output=False,
        load_input=True,
    )
    return [
        workflow_row
        for workflow_row in workflow_rows
        if automation_states_loader_module.get_automation_id(workflow_row) == automation_id
    ]


async def _stop_success_output_from_workflow_row(
    scheduler: typing.Any,
    workflow_row: dbos.WorkflowStatus,
) -> str | None | typing.Literal["output_error", "missing_stop_automation"]:
    result_text = await _resolve_success_output_text(scheduler, workflow_row)
    if not result_text:
        return None
    parsed_output = parse_automation_workflow_output(result_text)
    if parsed_output.error:
        return "output_error"
    job_dict = job_description_dict_from_output(parsed_output)
    automation_payload = job_dict["state"]["automation"]
    if automation_payload.get("post_actions", {}).get("stop_automation"):
        return result_text
    return "missing_stop_automation"


def _user_id_from_matching_workflow_rows(
    matching_rows: list[dbos.WorkflowStatus],
) -> str | None:
    sorted_rows = sorted(
        matching_rows,
        key=workflows_util_module._automation_child_workflow_sort_key,
        reverse=True,
    )
    for workflow_row in sorted_rows:
        workflow_inputs = workflows_util_module.get_automation_workflow_inputs(workflow_row)
        if workflow_inputs is not None:
            return workflow_inputs.task.user_id
    return None


async def _try_stop_output_from_terminal_workflow(
    scheduler: typing.Any,
    user_id: str | None,
    parent_workflow_id: str,
) -> str | None:
    terminal_workflow_row = await scheduler.resolve_latest_terminal_automation_workflow_for_parent_id(
        user_id,
        parent_workflow_id,
    )
    if terminal_workflow_row is None:
        return None
    stop_output = await _stop_success_output_from_workflow_row(
        scheduler,
        terminal_workflow_row,
    )
    if isinstance(stop_output, str):
        return stop_output
    return None


async def wait_for_stop_success_output(
    scheduler,
    automation_id: str,
    deadline_seconds: float,
    *,
    poll_interval_seconds: float = DEFAULT_WORKFLOW_POLL_INTERVAL_SECONDS,
) -> str:
    stop_deadline = time.monotonic() + deadline_seconds
    observed_statuses: set[str] = set()
    success_without_stop_automation = False
    success_with_output_error = False
    latest_success_empty_output_checks = 0
    latest_workflow_id: str | None = None
    latest_workflow_status: str | None = None
    matching_child_count = 0
    while time.monotonic() < stop_deadline:
        matching_rows = await _list_matching_automation_workflow_rows(scheduler, automation_id)
        matching_child_count = len(matching_rows)
        for workflow_row in matching_rows:
            observed_statuses.add(workflow_row.status)
        if not matching_rows:
            await asyncio.sleep(poll_interval_seconds)
            continue
        latest_workflow_row = max(
            matching_rows,
            key=workflows_util_module._automation_child_workflow_sort_key,
        )
        latest_workflow_id = latest_workflow_row.workflow_id
        latest_workflow_status = latest_workflow_row.status
        parent_workflow_id = latest_workflow_row.workflow_id[
            : node_constants_module.PARENT_WORKFLOW_ID_LENGTH
        ]
        user_id = _user_id_from_matching_workflow_rows(matching_rows)
        if latest_workflow_row.status == dbos.WorkflowStatusString.SUCCESS.value:
            stop_output = await _stop_success_output_from_workflow_row(
                scheduler,
                latest_workflow_row,
            )
            if isinstance(stop_output, str):
                return stop_output
            if stop_output == "output_error":
                success_with_output_error = True
            elif stop_output == "missing_stop_automation":
                success_without_stop_automation = True
            else:
                latest_success_empty_output_checks += 1
        else:
            terminal_stop_output = await _try_stop_output_from_terminal_workflow(
                scheduler,
                user_id,
                parent_workflow_id,
            )
            if terminal_stop_output is not None:
                return terminal_stop_output
        await asyncio.sleep(poll_interval_seconds)
    diagnostic_details = [
        f"observed workflow statuses: {sorted(observed_statuses) or ['none']}",
        f"matching child workflows: {matching_child_count}",
    ]
    if latest_workflow_id is not None:
        diagnostic_details.append(
            f"latest workflow: {latest_workflow_id!r} status={latest_workflow_status!r}"
        )
    if latest_success_empty_output_checks:
        diagnostic_details.append(
            f"latest SUCCESS child had no retrievable output ({latest_success_empty_output_checks} checks)"
        )
    if success_without_stop_automation:
        diagnostic_details.append("latest SUCCESS output without post_actions.stop_automation")
    if success_with_output_error:
        diagnostic_details.append("latest SUCCESS output with workflow error")
    pytest.fail(
        f"Timed out waiting for stop completion for {automation_id} "
        f"within {deadline_seconds}s; {'; '.join(diagnostic_details)}"
    )


async def wait_for_latest_automation_exchange_elements_until(
    scheduler: typing.Any,
    automation_id: str,
    elements_predicate: typing.Callable[[typing.Any], bool],
    deadline_seconds: float,
    failure_label: str,
    *,
    user_id: str | None = None,
    account_id: str | None = None,
    require_account_trading_open_orders: bool = False,
    poll_interval_seconds: float = DEFAULT_GRID_WORKFLOW_POLL_INTERVAL_SECONDS,
) -> typing.Any:
    if require_account_trading_open_orders and (user_id is None or account_id is None):
        raise ValueError(
            "user_id and account_id are required when require_account_trading_open_orders is True"
        )
    poll_deadline = time.monotonic() + deadline_seconds
    latest_workflow_id: str | None = None
    latest_workflow_status: str | None = None
    last_buy_count = 0
    last_sell_count = 0
    last_trade_count = 0
    last_account_trading_open_orders = 0
    while time.monotonic() < poll_deadline:
        matching_rows = await _list_matching_automation_workflow_rows(scheduler, automation_id)
        if not matching_rows:
            await asyncio.sleep(poll_interval_seconds)
            continue
        latest_workflow_row = workflows_util_module.get_latest_child_workflow(matching_rows)
        latest_workflow_id = latest_workflow_row.workflow_id
        latest_workflow_status = latest_workflow_row.status
        state_reader = automation_states_loader_module.get_automation_state_reader(latest_workflow_row)
        if state_reader is None:
            await asyncio.sleep(poll_interval_seconds)
            continue
        elements = state_reader.state.automation.exchange_account_elements
        last_buy_count, last_sell_count, last_trade_count = buy_sell_trade_counts_from_exchange_elements(
            elements
        )
        elements_predicate_met = elements_predicate(elements)
        account_trading_predicate_met = True
        if require_account_trading_open_orders:
            last_account_trading_open_orders = account_trading_open_orders_count(user_id, account_id)
            account_trading_predicate_met = last_account_trading_open_orders > 0
        if elements_predicate_met and account_trading_predicate_met:
            return elements
        await asyncio.sleep(poll_interval_seconds)
    diagnostic_details = [
        f"latest workflow: {latest_workflow_id!r} status={latest_workflow_status!r}",
        f"last EAE counts: buys={last_buy_count}, sells={last_sell_count}, trades={last_trade_count}",
    ]
    if require_account_trading_open_orders:
        diagnostic_details.append(
            f"last AccountTrading open orders: {last_account_trading_open_orders}"
        )
    pytest.fail(
        f"Timed out waiting for {failure_label} for {automation_id!r} "
        f"within {deadline_seconds}s; {'; '.join(diagnostic_details)}"
    )


async def enqueue_forced_trigger_and_await(
    scheduler: typing.Any,
    *,
    automation_id: str,
    user_id: str,
    user_action_id: str,
    timeout_seconds: float = 10.0,
) -> protocol_models_module.UserAction:
    signal_user_action = build_forced_trigger_signal_user_action(
        automation_id=automation_id,
        user_action_id=user_action_id,
    )
    try:
        await asyncio.wait_for(
            enqueue_user_action_workflow_and_await_terminal_result(
                scheduler,
                signal_user_action,
                user_id,
            ),
            timeout=timeout_seconds,
        )
    except TimeoutError as exc:
        raise AssertionError(
            f"execute_user_action forced-trigger signal timed out for {user_action_id!r}"
        ) from exc
    return signal_user_action


async def enqueue_user_action_workflow_and_await_terminal_result(
    scheduler: typing.Any,
    user_action_bundle: typing.Any,
    user_id: str,
):
    """``execute_user_action`` queues user actions; wait until the USER_ACTION_QUEUE workflow completes."""
    workflow_identifier_encoded = await scheduler_tasks_module.trigger_user_action_workflow(
        user_action_bundle,
        user_id,
    )
    terminal_handle_encoded = await scheduler.INSTANCE.retrieve_workflow_async(workflow_identifier_encoded)
    await terminal_handle_encoded.get_result()
