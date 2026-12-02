#  Drakkar-Software OctoBot-Node

import mock
import pytest

import octobot_protocol.models as protocol_models

import octobot_node.scheduler.global_view.automation_trigger as automation_trigger_module

_CHANGED_ORDERS_LOG_FORMAT = (
    "Triggering automation from changed open orders "
    "(account_id=%s, automation_id=%s, matched_orders=%s)"
)


def _automation_state(
    automation_id: str,
    *,
    account_id: str,
    order_ids: list[str],
    symbols: list[str] | None = None,
) -> protocol_models.AutomationState:
    resolved_symbols = symbols or ["BTC/USDT"] * len(order_ids)
    return protocol_models.AutomationState(
        id=automation_id,
        status=protocol_models.WorkflowStatus.RUNNING,
        metadata=protocol_models.AutomationMetadata(
            name=automation_id,
            description=automation_id,
        ),
        exchange_account_ids=[account_id],
        orders=[
            protocol_models.OrderSummary(id=order_id, symbol=symbol)
            for order_id, symbol in zip(order_ids, resolved_symbols, strict=True)
        ],
    )


def _changed_order_log_calls(mock_logger):
    return [
        call
        for call in mock_logger.info.call_args_list
        if call.args[0] == _CHANGED_ORDERS_LOG_FORMAT
    ]


@pytest.mark.asyncio
class TestAccountHasBoundRunningAutomation:
    async def test_true_when_running_automation_lists_account(self):
        automation = _automation_state(
            "automation-1",
            account_id="acc-1",
            order_ids=["order-1"],
        )
        with mock.patch.object(
            automation_trigger_module,
            "scheduler_api",
        ) as scheduler_api_mock:
            scheduler_api_mock.get_automation_states = mock.AsyncMock(return_value=[automation])
            assert await automation_trigger_module.account_has_bound_running_automation(
                "wallet-1",
                "acc-1",
            ) is True

    async def test_false_when_no_running_automation_for_account(self):
        automation = _automation_state(
            "automation-1",
            account_id="other-acc",
            order_ids=["order-1"],
        )
        with mock.patch.object(
            automation_trigger_module,
            "scheduler_api",
        ) as scheduler_api_mock:
            scheduler_api_mock.get_automation_states = mock.AsyncMock(return_value=[automation])
            assert await automation_trigger_module.account_has_bound_running_automation(
                "wallet-1",
                "acc-1",
            ) is False


class TestFormatMatchedOrdersForLog:
    def test_sorts_by_id_and_symbol(self):
        orders = [
            protocol_models.OrderSummary(id="b-id", symbol="ETH/USDT"),
            protocol_models.OrderSummary(id="a-id", symbol="BTC/USDT"),
        ]
        formatted = automation_trigger_module._format_matched_orders_for_log(orders)
        assert formatted == "id=a-id symbol=BTC/USDT, id=b-id symbol=ETH/USDT"

    def test_empty_list(self):
        assert automation_trigger_module._format_matched_orders_for_log([]) == ""


@pytest.mark.asyncio
class TestTriggerAccountAutomations:
    async def test_triggers_only_matching_automation_sequentially(self):
        matching_automation = _automation_state(
            "automation-gv-fill",
            account_id="acc-sim-1",
            order_ids=["gv-order-fill-1"],
        )
        non_matching_automation = _automation_state(
            "automation-gv-no-trigger",
            account_id="acc-sim-1",
            order_ids=["gv-order-stays-open"],
        )
        trigger_calls: list[str] = []
        mock_logger = mock.Mock()

        async def _record_trigger(user_id: str, automation_id: str) -> None:
            trigger_calls.append(automation_id)

        with mock.patch.object(
            automation_trigger_module,
            "scheduler_api",
        ) as scheduler_api_mock, mock.patch.object(
            automation_trigger_module,
            "_logger",
            return_value=mock_logger,
        ), mock.patch.object(
            automation_trigger_module,
            "_trigger_automation_and_wait",
            side_effect=_record_trigger,
        ):
            scheduler_api_mock.get_automation_states = mock.AsyncMock(
                return_value=[matching_automation, non_matching_automation],
            )
            await automation_trigger_module.trigger_account_automations(
                "wallet-1",
                "acc-sim-1",
                {"gv-order-fill-1"},
            )
        assert trigger_calls == ["automation-gv-fill"]
        log_calls = _changed_order_log_calls(mock_logger)
        assert len(log_calls) == 1
        assert log_calls[0].args[1:] == (
            "acc-sim-1",
            "automation-gv-fill",
            "id=gv-order-fill-1 symbol=BTC/USDT",
        )

    async def test_no_log_or_trigger_when_no_matching_orders(self):
        non_matching_automation = _automation_state(
            "automation-gv-no-trigger",
            account_id="acc-sim-1",
            order_ids=["gv-order-stays-open"],
        )
        mock_logger = mock.Mock()
        trigger_mock = mock.AsyncMock()
        with mock.patch.object(
            automation_trigger_module,
            "scheduler_api",
        ) as scheduler_api_mock, mock.patch.object(
            automation_trigger_module,
            "_logger",
            return_value=mock_logger,
        ), mock.patch.object(
            automation_trigger_module,
            "_trigger_automation_and_wait",
            trigger_mock,
        ):
            scheduler_api_mock.get_automation_states = mock.AsyncMock(
                return_value=[non_matching_automation],
            )
            await automation_trigger_module.trigger_account_automations(
                "wallet-1",
                "acc-sim-1",
                {"gv-order-gone"},
            )
        trigger_mock.assert_not_awaited()
        assert _changed_order_log_calls(mock_logger) == []

    async def test_logs_all_matched_orders_on_one_automation(self):
        matching_automation = _automation_state(
            "automation-gv-fill",
            account_id="acc-sim-1",
            order_ids=["order-z", "order-a"],
            symbols=["ETH/USDT", "BTC/USDT"],
        )
        mock_logger = mock.Mock()
        with mock.patch.object(
            automation_trigger_module,
            "scheduler_api",
        ) as scheduler_api_mock, mock.patch.object(
            automation_trigger_module,
            "_logger",
            return_value=mock_logger,
        ), mock.patch.object(
            automation_trigger_module,
            "_trigger_automation_and_wait",
            mock.AsyncMock(),
        ):
            scheduler_api_mock.get_automation_states = mock.AsyncMock(
                return_value=[matching_automation],
            )
            await automation_trigger_module.trigger_account_automations(
                "wallet-1",
                "acc-sim-1",
                {"order-z", "order-a"},
            )
        log_calls = _changed_order_log_calls(mock_logger)
        assert len(log_calls) == 1
        assert log_calls[0].args[1:] == (
            "acc-sim-1",
            "automation-gv-fill",
            "id=order-a symbol=BTC/USDT, id=order-z symbol=ETH/USDT",
        )

    async def test_logs_and_triggers_once_per_matching_automation(self):
        automation_a = _automation_state(
            "automation-a",
            account_id="acc-sim-1",
            order_ids=["changed-a"],
        )
        automation_b = _automation_state(
            "automation-b",
            account_id="acc-sim-1",
            order_ids=["changed-b"],
        )
        trigger_calls: list[str] = []
        mock_logger = mock.Mock()

        async def _record_trigger(user_id: str, automation_id: str) -> None:
            trigger_calls.append(automation_id)

        with mock.patch.object(
            automation_trigger_module,
            "scheduler_api",
        ) as scheduler_api_mock, mock.patch.object(
            automation_trigger_module,
            "_logger",
            return_value=mock_logger,
        ), mock.patch.object(
            automation_trigger_module,
            "_trigger_automation_and_wait",
            side_effect=_record_trigger,
        ):
            scheduler_api_mock.get_automation_states = mock.AsyncMock(
                return_value=[automation_a, automation_b],
            )
            await automation_trigger_module.trigger_account_automations(
                "wallet-1",
                "acc-sim-1",
                {"changed-a", "changed-b"},
            )
        assert trigger_calls == ["automation-a", "automation-b"]
        log_calls = _changed_order_log_calls(mock_logger)
        assert len(log_calls) == 2
        assert log_calls[0].args[1:] == (
            "acc-sim-1",
            "automation-a",
            "id=changed-a symbol=BTC/USDT",
        )
        assert log_calls[1].args[1:] == (
            "acc-sim-1",
            "automation-b",
            "id=changed-b symbol=BTC/USDT",
        )

    async def test_empty_changed_order_ids_does_not_log_or_trigger(self):
        mock_logger = mock.Mock()
        trigger_mock = mock.AsyncMock()
        get_states_mock = mock.AsyncMock()
        with mock.patch.object(
            automation_trigger_module,
            "scheduler_api",
        ) as scheduler_api_mock, mock.patch.object(
            automation_trigger_module,
            "_logger",
            return_value=mock_logger,
        ), mock.patch.object(
            automation_trigger_module,
            "_trigger_automation_and_wait",
            trigger_mock,
        ):
            scheduler_api_mock.get_automation_states = get_states_mock
            await automation_trigger_module.trigger_account_automations(
                "wallet-1",
                "acc-sim-1",
                set(),
            )
        get_states_mock.assert_not_awaited()
        trigger_mock.assert_not_awaited()
        mock_logger.info.assert_not_called()


@pytest.mark.asyncio
class TestTriggerAutomationAndWait:
    async def test_logs_info_sequence_when_waiting_for_workflow(self):
        import octobot_node.scheduler as scheduler_package

        mock_logger = mock.Mock()
        scheduler = mock.Mock()
        scheduler.resolve_active_automation_workflow_ids_for_parent_id = mock.AsyncMock(
            return_value=["workflow-1"],
        )
        with (
            mock.patch.object(
                scheduler_package,
                "SCHEDULER",
                scheduler,
            ),
            mock.patch.object(
                automation_trigger_module,
                "_logger",
                return_value=mock_logger,
            ),
            mock.patch.object(
                automation_trigger_module.scheduler_tasks,
                "send_forced_trigger_to_active_automation",
                mock.AsyncMock(),
            ) as send_trigger_mock,
            mock.patch.object(
                automation_trigger_module,
                "_wait_for_workflow_iteration_success",
                mock.AsyncMock(),
            ) as wait_mock,
        ):
            await automation_trigger_module._trigger_automation_and_wait(
                "wallet-1",
                "automation-1",
            )

        send_trigger_mock.assert_awaited_once_with("automation-1", "wallet-1")
        wait_mock.assert_awaited_once_with("workflow-1")
        info_messages = [call.args[0] for call in mock_logger.info.call_args_list]
        assert info_messages == [
            "Starting forced automation trigger (automation_id=%s, user_id=%s)",
            "Resolved active workflow before trigger (automation_id=%s, workflow_id=%s)",
            "Forced trigger sent (automation_id=%s, user_id=%s)",
            "Waiting for automation workflow iteration (workflow_id=%s)",
            "Finished waiting for automation workflow iteration (workflow_id=%s)",
        ]
        assert mock_logger.info.call_args_list[0].args[1:] == ("automation-1", "wallet-1")
        assert mock_logger.info.call_args_list[1].args[1:] == ("automation-1", "workflow-1")
        assert mock_logger.info.call_args_list[2].args[1:] == ("automation-1", "wallet-1")
        assert mock_logger.info.call_args_list[3].args[1:] == ("workflow-1",)
        assert mock_logger.info.call_args_list[4].args[1:] == ("workflow-1",)
        mock_logger.warning.assert_not_called()