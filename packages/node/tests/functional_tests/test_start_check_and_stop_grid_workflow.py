#  This file is part of OctoBot Node (https://github.com/Drakkar-Software/OctoBot-Node)
#  Copyright (c) 2025 Drakkar-Software, All rights reserved.
#
#  OctoBot is free software; you can redistribute it and/or
#  modify it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 3.0 of the License, or (at your
#  option) any later version.
#
#  OctoBot is distributed in the hope that it will be useful, but WITHOUT ANY
#  WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
#  FOR A PARTICULAR PURPOSE. See the GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License along with
#  OctoBot. If not, see https://www.gnu.org/licenses/.

import asyncio
import logging
import mock
import time
import typing

import dbos
import pytest

import octobot_protocol.models as octobot_protocol_models

from .util import authenticator_mocks as authenticator_mocks_module
from .util import grid_workflow as grid_sim_util
from .util import price_mocks as price_mocks_module
from .util import protocol_assertions as protocol_assertions_module
from .util import user_action_assertions as user_action_assertions_module
from .util import workflow_common as workflow_common_module

import octobot.community.authentication as community_authentication_module
import octobot_flow.entities as octobot_flow_entities
import octobot_node.config
import octobot_node.scheduler
import octobot_node.scheduler.automations.automation_states_loader as automation_states_loader_module
import octobot_node.scheduler.workflows_util as workflows_util_module
import octobot_flow.repositories.exchange as octobot_flow_repositories_exchange_module

from tests.scheduler import temp_dbos_scheduler


_T_ENQUEUE_SECONDS = 5.0
_T_GRID_SECONDS = workflow_common_module.functional_timeout_seconds(20.0)
_T_SIGNAL_SECONDS = 5.0
_T_STOP_SEND_SECONDS = 5.0
_T_STOP_COMPLETE_SECONDS = workflow_common_module.functional_timeout_seconds(10.0)
_T_RESTART_ENQUEUE_SECONDS = 10.0
_T_RESTART_RUNNING_SECONDS = workflow_common_module.functional_timeout_seconds(30.0)
# Fast poll after stop/signal send; protocol status may flip RUNNING→COMPLETED quickly on CI.
_POST_STOP_PROTOCOL_POLL_SECONDS = 0.05

_GRID_ACCOUNT_ID = "functional_grid_account"
_GRID_AUTOMATION_DISPLAY_NAME = "test_grid_trigger_automation"
_GRID_AUTOMATION_CONFIGURATION_ID = "c3d4e5f6-a7b8-4901-c234-56789abcdef0"


class TestTriggerTaskGridDbosIntegration:
    @pytest.mark.asyncio
    async def test_trigger_task_grid_simulator_two_iterations_then_stop(self, tmp_path, temp_dbos_scheduler, caplog):
        """
        End-to-end grid automation lifecycle on the simulator exchange.

        Flow: create automation → wait for baseline grid → forced-trigger signal (fixed price,
        no new orders) → stop automation → verify clean termination with preserved ladder.
        """
        # Step 0 — Pin BTC/USDC close so grid placement and forced iteration stay deterministic.
        patched_fetch_tickers = price_mocks_module.tickers_repository_fetch_tickers_btc_usdc_close_override(
            lambda: grid_sim_util.FIXED_BTC_USDC_CLOSE
        )
        patched_fetch_ohlcv = price_mocks_module.fetch_ohlcv_side_effect_for_close_price(
            lambda: grid_sim_util.FIXED_BTC_USDC_CLOSE
        )
        user_id = workflow_common_module.SIMULATOR_GRID_TEST_COMMUNITY_USER_ID
        protocol_account = workflow_common_module.protocol_account_for_functional(
            account_id=_GRID_ACCOUNT_ID,
            usdc_total=1000.0,
            account_name="Start/stop functional grid account",
        )
        create_user_action = grid_sim_util.build_create_grid_user_action(
            account_id=_GRID_ACCOUNT_ID,
            name=_GRID_AUTOMATION_DISPLAY_NAME,
            automation_id=_GRID_AUTOMATION_CONFIGURATION_ID,
        )

        # Step 0 (continued) — Import test wallet so CommunityRepository.user_id_to_evm() can resolve the EVM address
        # from the Starfish user_id inside automation_workflow.py (needed for auth_details assertion).
        authentication_instance = authenticator_mocks_module.build_community_authentication(
            workflow_common_module.SIMULATOR_GRID_TEST_PRIVATE_KEY,
            workflow_common_module.SIMULATOR_GRID_TEST_WALLET_PASSPHRASE,
        )

        # Step 0 (continued) — Mock only market data and sync providers; DBOS scheduler and flow run for real.
        with (
            mock.patch.object(
                community_authentication_module.CommunityAuthentication,
                "instance",
                return_value=authentication_instance,
            ),
            mock.patch.object(
                octobot_flow_repositories_exchange_module.TickersRepository,
                "fetch_tickers",
                new=patched_fetch_tickers,
            ),
            mock.patch.object(
                octobot_flow_repositories_exchange_module.OhlcvRepository,
                "fetch_ohlcv",
                side_effect=patched_fetch_ohlcv,
            ),
            mock.patch(
                "octobot_sync.sync.collection_providers.AccountProvider.instance",
                return_value=mock.Mock(
                    get_item=mock.Mock(return_value=protocol_account),
                    get_exchange_config=mock.Mock(
                        return_value=workflow_common_module.protocol_exchange_config_for_grid_functional(),
                    ),
                ),
            ),
            mock.patch.object(octobot_node.config.settings, "TASKS_SERVER_RSA_PRIVATE_KEY", None),
            mock.patch.object(octobot_node.config.settings, "TASKS_SERVER_ECDSA_PRIVATE_KEY", None),
        ):
            with workflow_common_module.use_seeded_functional_strategy_provider(
                base_folder=tmp_path / "functional-strategies",
                user_id=user_id,
                strategies=grid_sim_util.seeded_grid_strategy_for_functional_wallet(
                    stored_strategy_id=grid_sim_util.SIMULATOR_GRID_DEFAULT_STRATEGY_ID,
                ),
            ):
                # Seed trading state as CreateAccountActionExecutor would; persist_account_trading requires it.
                workflow_common_module.seed_empty_account_trading_state(user_id, _GRID_ACCOUNT_ID)
                # Step 1 — Enqueue AUTOMATION_CREATE user action; expect a COMPLETED create result and a running workflow.
                try:
                    await asyncio.wait_for(
                        workflow_common_module.enqueue_user_action_workflow_and_await_terminal_result(
                            temp_dbos_scheduler,
                            create_user_action,
                            user_id,
                        ),
                        timeout=_T_ENQUEUE_SECONDS,
                    )
                except TimeoutError as exc:
                    raise AssertionError("execute_user_action timed out enqueueing automation workflow") from exc

                await user_action_assertions_module.assert_user_action_selector_completed_automation_create(
                    user_id=user_id,
                    user_action_id=create_user_action.id,
                    expected_workflow_id=None,
                )

                caplog.set_level(logging.INFO)
                caplog.clear()

                # Step 2 — Poll until the simulator grid reaches baseline: 2 open buys, 2 open sells, 1 trade.
                grid_deadline = time.monotonic() + _T_GRID_SECONDS
                automation_reader_matching: typing.Any = None
                workflow_row_matching: typing.Any = None
                metadata_automation_id = user_action_assertions_module.resolve_create_automation_metadata_id(
                    create_user_action,
                )
                assert metadata_automation_id == _GRID_AUTOMATION_CONFIGURATION_ID
                while time.monotonic() < grid_deadline:
                    workflow_rows = await temp_dbos_scheduler.INSTANCE.list_workflows_async()
                    grid_predicate_met = False
                    for workflow_row in workflow_rows:
                        workflow_automation_id = automation_states_loader_module.get_automation_id(workflow_row)
                        if workflow_automation_id != metadata_automation_id:
                            continue
                        state_reader = automation_states_loader_module.get_automation_state_reader(workflow_row)
                        if state_reader is None:
                            continue
                        elements = state_reader.state.automation.exchange_account_elements
                        buy_orders, sell_orders, trade_bucket = (
                            workflow_common_module.buy_sell_trade_counts_from_exchange_elements(elements)
                        )
                        automation_reader_matching = automation_reader_matching or state_reader
                        if grid_sim_util.is_simulator_grid_baseline_exactly_one_trade(
                            buy_orders,
                            sell_orders,
                            trade_bucket,
                        ):
                            automation_reader_matching = state_reader
                            workflow_row_matching = workflow_row
                            grid_predicate_met = True
                            break
                    if grid_predicate_met:
                        break
                    await asyncio.sleep(workflow_common_module.DEFAULT_GRID_WORKFLOW_POLL_INTERVAL_SECONDS)
                else:
                    if automation_reader_matching is None:
                        pytest.fail(
                            "Timed out before any readable automation workflow state existed for automation_1"
                        )
                    last_buys, last_sells, last_trades = (
                        workflow_common_module.buy_sell_trade_counts_from_exchange_elements(
                            automation_reader_matching.state.automation.exchange_account_elements
                        )
                    )
                    pytest.fail(
                        f"Timed out waiting for grid state (wanted 2 buy, 2 sell, 1 trade); "
                        f"last seen buys={last_buys}, sells={last_sells}, trades={last_trades}"
                    )

                # Step 2 (continued) — Assert baseline counts and that protocol AutomationState mirrors exchange elements.
                elems_after_grid = automation_reader_matching.state.automation.exchange_account_elements
                buys_grid, sells_grid, trades_grid = workflow_common_module.buy_sell_trade_counts_from_exchange_elements(
                    elems_after_grid
                )
                assert grid_sim_util.is_simulator_grid_baseline_exactly_one_trade(buys_grid, sells_grid, trades_grid)
                assert workflow_common_module.caplog_mentions_initial_portfolio_optimization(caplog)

                assert workflow_row_matching is not None
                await user_action_assertions_module.assert_user_action_selector_completed_automation_create(
                    user_id=user_id,
                    user_action_id=create_user_action.id,
                    expected_workflow_id=workflow_row_matching.workflow_id,
                )
                protocol_state_after_step1 = await workflow_common_module.load_protocol_automation_state_for_workflow(
                    workflow_common_module.SIMULATOR_GRID_TEST_COMMUNITY_USER_ID,
                    workflow_row_matching,
                )
                protocol_assertions_module.assert_protocol_automation_matches_exchange_account_elements(
                    protocol_state_after_step1,
                    elems_after_grid,
                    expected_automation_task_status=octobot_protocol_models.WorkflowStatus.RUNNING,
                    expected_exchange_account_id=_GRID_ACCOUNT_ID,
                )
                protocol_assertions_module.assert_protocol_automation_metadata_name(
                    protocol_state_after_step1,
                    _GRID_AUTOMATION_DISPLAY_NAME,
                )

                # Step 3 — Enqueue AUTOMATION_SIGNAL (forced_trigger); exercises SignalAutomationActionExecutor end-to-end.
                parent_automation_id = await user_action_assertions_module.get_created_automation_id_from_user_action(
                    user_action_id=create_user_action.id,
                    user_id=user_id,
                )
                assert parent_automation_id == metadata_automation_id
                signal_user_action = workflow_common_module.build_forced_trigger_signal_user_action(
                    automation_id=parent_automation_id,
                    user_action_id="ua-signal-forced-grid-functional",
                )
                try:
                    await asyncio.wait_for(
                        workflow_common_module.enqueue_user_action_workflow_and_await_terminal_result(
                            temp_dbos_scheduler,
                            signal_user_action,
                            user_id,
                        ),
                        timeout=_T_SIGNAL_SECONDS,
                    )
                except TimeoutError as exc:
                    raise AssertionError("execute_user_action forced-trigger signal timed out") from exc

                await user_action_assertions_module.assert_user_action_selector_completed_automation_signal(
                    user_id=user_id,
                    user_action_id=signal_user_action.id,
                )

                # Step 3 (continued) — At fixed price, forced iteration must not add orders; ladder stays 2/2/1 and RUNNING.
                workflow_row_after_signal: typing.Any = None
                elements_after_signal: typing.Any = None
                signal_deadline = time.monotonic() + _T_SIGNAL_SECONDS
                while time.monotonic() < signal_deadline:
                    for workflow_row in await temp_dbos_scheduler.INSTANCE.list_workflows_async():
                        if automation_states_loader_module.get_automation_id(workflow_row) != metadata_automation_id:
                            continue
                        reader_after_signal = automation_states_loader_module.get_automation_state_reader(
                            workflow_row
                        )
                        if reader_after_signal is None:
                            continue
                        candidate_elements = reader_after_signal.state.automation.exchange_account_elements
                        candidate_buys, candidate_sells, candidate_trades = (
                            workflow_common_module.buy_sell_trade_counts_from_exchange_elements(candidate_elements)
                        )
                        if not grid_sim_util.is_simulator_grid_baseline_exactly_one_trade(
                            candidate_buys,
                            candidate_sells,
                            candidate_trades,
                        ):
                            continue
                        workflow_row_after_signal = workflow_row
                        elements_after_signal = candidate_elements
                        break
                    if workflow_row_after_signal is not None:
                        break
                    await asyncio.sleep(_POST_STOP_PROTOCOL_POLL_SECONDS)
                assert workflow_row_after_signal is not None
                protocol_state_after_signal = await workflow_common_module.load_protocol_automation_state_for_workflow(
                    workflow_common_module.SIMULATOR_GRID_TEST_COMMUNITY_USER_ID,
                    workflow_row_after_signal,
                )
                protocol_assertions_module.assert_protocol_automation_matches_exchange_account_elements(
                    protocol_state_after_signal,
                    elements_after_signal,
                    expected_automation_task_status=octobot_protocol_models.WorkflowStatus.RUNNING,
                )
                protocol_assertions_module.assert_protocol_automation_metadata_name(
                    protocol_state_after_signal,
                    _GRID_AUTOMATION_DISPLAY_NAME,
                )

                # Step 4 — Enqueue AUTOMATION_STOP; stop payload targets the parent workflow id (UUID prefix).
                stop_user_action = workflow_common_module.build_stop_user_action(
                    automation_id=parent_automation_id,
                    user_action_id="ua-stop-grid-functional",
                    cancel_orders=True,
                )
                try:
                    await asyncio.wait_for(
                        workflow_common_module.enqueue_user_action_workflow_and_await_terminal_result(
                            temp_dbos_scheduler,
                            stop_user_action,
                            user_id,
                        ),
                        timeout=_T_STOP_SEND_SECONDS,
                    )
                except TimeoutError as exc:
                    raise AssertionError("execute_user_action stop timed out") from exc

                await user_action_assertions_module.assert_user_action_selector_completed_automation_stop(
                    user_id=user_id,
                    user_action_id=stop_user_action.id,
                )

                # Step 4 (continued) — After stop is sent, protocol status may already be RUNNING or COMPLETED.
                workflow_row_after_stop_send: typing.Any = None
                elements_after_stop_send: typing.Any = None
                stop_send_deadline = time.monotonic() + _T_STOP_SEND_SECONDS
                while time.monotonic() < stop_send_deadline:
                    for workflow_row in sorted(
                        await temp_dbos_scheduler.INSTANCE.list_workflows_async(),
                        key=lambda workflow_status: workflow_status.updated_at or 0,
                        reverse=True,
                    ):
                        if automation_states_loader_module.get_automation_id(workflow_row) != metadata_automation_id:
                            continue
                        reader_after_send = automation_states_loader_module.get_automation_state_reader(workflow_row)
                        if reader_after_send is None:
                            continue
                        workflow_row_after_stop_send = workflow_row
                        elements_after_stop_send = reader_after_send.state.automation.exchange_account_elements
                        break
                    if workflow_row_after_stop_send is not None:
                        break
                    await asyncio.sleep(_POST_STOP_PROTOCOL_POLL_SECONDS)
                assert workflow_row_after_stop_send is not None
                protocol_state_after_stop_send = await workflow_common_module.load_protocol_automation_state_for_workflow(
                    workflow_common_module.SIMULATOR_GRID_TEST_COMMUNITY_USER_ID,
                    workflow_row_after_stop_send,
                )
                observed_protocol_status = protocol_state_after_stop_send.status
                acceptable_protocol_statuses = (
                    octobot_protocol_models.WorkflowStatus.RUNNING,
                    octobot_protocol_models.WorkflowStatus.COMPLETED,
                )
                if observed_protocol_status not in acceptable_protocol_statuses:
                    pytest.fail(
                        f"Unexpected AutomationState.status after stop send: {observed_protocol_status.value!r}; "
                        f"expected one of {[task_status.value for task_status in acceptable_protocol_statuses]}"
                    )
                protocol_assertions_module.assert_protocol_automation_matches_exchange_account_elements(
                    protocol_state_after_stop_send,
                    elements_after_stop_send,
                    expected_automation_task_status=observed_protocol_status,
                    expected_exchange_account_id=_GRID_ACCOUNT_ID,
                )
                protocol_assertions_module.assert_protocol_automation_metadata_name(
                    protocol_state_after_stop_send,
                    _GRID_AUTOMATION_DISPLAY_NAME,
                )

                # Step 5 — Wait for the automation workflow to finish with post_actions.stop_automation set.
                final_output_text = await workflow_common_module.wait_for_stop_success_output(
                    temp_dbos_scheduler,
                    metadata_automation_id,
                    _T_STOP_COMPLETE_SECONDS,
                )

                # Step 5 (continued) — Final job output: no error, stop flag, cancelled orders, wallet in auth.
                assert final_output_text is not None
                parsed_final = workflow_common_module.parse_automation_workflow_output(final_output_text)
                assert parsed_final.error is None
                final_job = workflow_common_module.job_description_dict_from_output(parsed_final)
                # OctoBotActionsJobDescription serialises only non-default fields (empty params omitted).
                # The EVM address (SIMULATOR_GRID_TEST_COMMUNITY_WALLET_ADDRESS) is translated from the
                # Starfish user_id by CommunityRepository.user_id_to_evm() and merged into auth_details as wallet_address.
                assert set(final_job.keys()) == {"auth_details", "state"}
                final_auth_details = octobot_flow_entities.UserAuthentication.from_dict(
                    final_job["auth_details"]
                )
                assert final_auth_details.wallet_address == workflow_common_module.SIMULATOR_GRID_TEST_COMMUNITY_WALLET_ADDRESS
                final_automation = final_job["state"]["automation"]
                assert final_automation["post_actions"]["stop_automation"] is True
                final_elements = final_automation["exchange_account_elements"]
                final_buys, final_sells, final_trades = workflow_common_module.buy_sell_trade_counts_from_exchange_elements(
                    final_elements
                )
                assert grid_sim_util.is_simulator_grid_stopped_with_one_trade(
                    final_buys,
                    final_sells,
                    final_trades,
                )
                workflow_common_module.assert_account_trading_has_no_open_orders(user_id, _GRID_ACCOUNT_ID)

                # Step 6 — Latest SUCCESS workflow row exposes COMPLETED protocol AutomationState matching final output.
                success_rows = [
                    workflow_row
                    for workflow_row in await temp_dbos_scheduler.INSTANCE.list_workflows_async()
                    if workflow_row.status == dbos.WorkflowStatusString.SUCCESS.value
                    and automation_states_loader_module.get_automation_id(workflow_row) == metadata_automation_id
                ]
                assert success_rows, "expected at least one SUCCESS workflow for automation after stop"
                final_workflow_row = max(success_rows, key=lambda workflow_status: workflow_status.updated_at or 0)
                protocol_state_final = await workflow_common_module.load_protocol_automation_state_for_workflow(
                    workflow_common_module.SIMULATOR_GRID_TEST_COMMUNITY_USER_ID,
                    final_workflow_row,
                )
                protocol_assertions_module.assert_protocol_automation_matches_exchange_account_elements(
                    protocol_state_final,
                    final_elements,
                    expected_automation_task_status=octobot_protocol_models.WorkflowStatus.COMPLETED,
                    expected_exchange_account_id=_GRID_ACCOUNT_ID,
                )
                protocol_assertions_module.assert_protocol_automation_metadata_name(
                    protocol_state_final,
                    _GRID_AUTOMATION_DISPLAY_NAME,
                )

                restart_user_action = workflow_common_module.build_restart_user_action(
                    automation_id=parent_automation_id,
                    user_action_id=f"ua-restart-{create_user_action.id}",
                )
                try:
                    await asyncio.wait_for(
                        workflow_common_module.enqueue_user_action_workflow_and_await_terminal_result(
                            temp_dbos_scheduler,
                            restart_user_action,
                            user_id,
                        ),
                        timeout=_T_RESTART_ENQUEUE_SECONDS,
                    )
                except TimeoutError as exc:
                    raise AssertionError("execute_user_action timed out enqueueing automation restart") from exc

                await user_action_assertions_module.assert_user_action_selector_completed_automation_restart(
                    user_id=user_id,
                    user_action_id=restart_user_action.id,
                )

                await workflow_common_module.wait_for_latest_automation_exchange_elements_until(
                    temp_dbos_scheduler,
                    metadata_automation_id,
                    lambda elements: grid_sim_util.is_simulator_grid_baseline_at_least_one_trade(
                        *workflow_common_module.buy_sell_trade_counts_from_exchange_elements(elements)
                    ),
                    _T_RESTART_RUNNING_SECONDS,
                    "restarted grid ladder (2 buy, 2 sell, >=1 trade) with AccountTrading open orders",
                    user_id=user_id,
                    account_id=_GRID_ACCOUNT_ID,
                    require_account_trading_open_orders=True,
                )
                automation_workflow_rows = [
                    workflow_row
                    for workflow_row in await temp_dbos_scheduler.INSTANCE.list_workflows_async()
                    if automation_states_loader_module.get_automation_id(workflow_row)
                    == metadata_automation_id
                ]
                assert automation_workflow_rows, "expected automation workflows after restart"
                workflow_row_after_restart = max(
                    automation_workflow_rows,
                    key=lambda workflow_status: workflow_status.updated_at or 0,
                )
                protocol_state_after_restart = (
                    await workflow_common_module.load_protocol_automation_state_for_workflow(
                        workflow_common_module.SIMULATOR_GRID_TEST_COMMUNITY_USER_ID,
                        workflow_row_after_restart,
                    )
                )
                protocol_assertions_module.assert_protocol_automation_metadata_name(
                    protocol_state_after_restart,
                    _GRID_AUTOMATION_DISPLAY_NAME,
                )
