import asyncio
import datetime
import json
import typing

import mock
import pytest

import octobot_sync.sync.collection_backend.errors as collection_errors
import octobot_commons.dsl_interpreter as dsl_interpreter
import octobot_commons.str_util as str_util
import tentacles.Evaluator.TA.momentum_evaluator.momentum as momentum_evaluator
import tentacles.Evaluator.Strategies.mixed_strategies_evaluator.mixed_strategies as mixed_strategies_evaluator
import octobot_flow.entities as flow_entities
import octobot_protocol.models as protocol_models
import tentacles.Trading.Mode.dca_trading_mode.dca_trading as dca_trading
import tentacles.Trading.Mode.grid_trading_mode.grid_trading as grid_trading
import tentacles.Trading.Mode.index_trading_mode.index_trading as index_trading

import octobot_node.errors as node_errors
import octobot_node.models as node_models
import octobot_node.scheduler.user_actions.user_actions_executor.automation.create_automation as create_automation_executor
import octobot_node.scheduler.user_actions.user_actions_executor.util.action_details_factory as action_details_factory

from ..account import account_executor_test_utils
from .. import provider_assertions
from ..util import trading_tentacles_test_utils

_ACCOUNT_PROVIDER_INSTANCE_PATCH = (
    "octobot_sync.sync.collection_providers.AccountProvider.instance"
)
_STRATEGY_PROVIDER_INSTANCE_PATCH = (
    "octobot_sync.sync.collection_providers.StrategyProvider.instance"
)
_TEST_WALLET_ADDRESS = "0xaaabbbcccddd"

_DEFAULT_STORED_STRATEGY_ID = "7c5e8fd1-a3b9-41d2-b6c1-92e4e6b0c3a1"
_DEFAULT_STORED_STRATEGY_VERSION = "2.4.1"
_TEST_ACCOUNT_TS = datetime.datetime(2026, 3, 12, 9, 0, tzinfo=datetime.UTC)


def _default_strategy_reference(
    *,
    strategy_id: str = _DEFAULT_STORED_STRATEGY_ID,
    version: str = _DEFAULT_STORED_STRATEGY_VERSION,
    emit_signals: bool = False,
) -> protocol_models.StrategyReference:
    return protocol_models.StrategyReference(
        id=strategy_id,
        version=version,
        emit_signals=emit_signals,
    )


_DEFAULT_AUTOMATION_CONFIGURATION_ID = "741ce171-dac9-40be-83dc-b443c0eaf0e2"


def _automation_configuration(
    *,
    name: str,
    strategy_reference: protocol_models.StrategyReference,
    account_id: str | None = "acc-1",
    created_at: datetime.datetime | None = None,
    automation_id: str | None = None,
) -> protocol_models.AutomationConfiguration:
    configuration_fields = {
        "name": name,
        "created_at": (
            created_at
            if created_at is not None
            else datetime.datetime(2026, 5, 14, 11, 30, tzinfo=datetime.UTC)
        ),
        "strategy": strategy_reference,
        "accounts": (
            [protocol_models.AccountReference(id=account_id)]
            if account_id is not None
            else []
        ),
    }
    if automation_id is not None:
        configuration_fields["id"] = automation_id
    return protocol_models.AutomationConfiguration(**configuration_fields)


def _stored_strategy_matching_reference(
    strategy_reference: protocol_models.StrategyReference,
    configuration_instance: typing.Any,
) -> protocol_models.Strategy:
    return protocol_models.Strategy(
        id=strategy_reference.id,
        version=strategy_reference.version,
        name="Seeded automation strategy",
        reference_market="USDT",
        configuration=protocol_models.StrategyConfiguration(configuration_instance),
    )


def _wrap(configuration_payload) -> protocol_models.UserActionConfiguration:
    return protocol_models.UserActionConfiguration.from_json(configuration_payload.to_json())


def _stub_account_provider(account_mock, account: protocol_models.Account) -> None:
    account_executor_test_utils.stub_account_provider(account_mock, account)


def _minimal_exchange_account(*, account_id: str) -> protocol_models.Account:
    return account_executor_test_utils.minimal_exchange_account(account_id=account_id)


def _user_action_with_context(
    *,
    action_id: str,
    payload: protocol_models.CreateAutomationConfiguration,
) -> protocol_models.UserAction:
    return protocol_models.UserAction(id=action_id, configuration=_wrap(payload))


def _assert_init_action_matches_minimal_account(
    *,
    init_action_details,
    expected_automation_id: str,
    account_id: str,
    protocol_account: protocol_models.Account,
    strategy_reference: protocol_models.StrategyReference,
) -> None:
    assert init_action_details.id == "action_init"
    init_config = init_action_details.config
    metadata = init_config["automation"]["metadata"]
    assert metadata["automation_id"] == expected_automation_id
    assert metadata["strategy_id"] == strategy_reference.id
    assert metadata["strategy_version"] == strategy_reference.version
    assert metadata.get("emit_signals", False) is bool(strategy_reference.emit_signals)

    portfolio_content = init_config["automation"]["exchange_account_elements"]["portfolio"]["content"]
    assert portfolio_content["USDT"]["available"] == 1000.0
    assert portfolio_content["USDT"]["total"] == 1000.0
    exch_meta = init_config["exchange_account_details"]["metadata"]
    assert exch_meta["name"] == "Test account"
    expected_ts = protocol_account.updated_at
    if expected_ts.tzinfo is None:
        expected_ts = expected_ts.replace(tzinfo=datetime.UTC)
    assert exch_meta["updated_at"] == pytest.approx(expected_ts.timestamp())
    assert init_config["exchange_account_details"]["exchange_details"]["internal_name"] == "binanceus"
    assert init_config["exchange_account_details"]["exchange_details"]["exchange_account_id"] == "remote-1"
    assert init_config["exchange_account_details"]["portfolio"]["unit"] == "USDT"


def _expected_trading_tentacles_dsl_script(
    *,
    trading_configuration: protocol_models.TradingTentaclesConfiguration,
) -> str:
    return action_details_factory.trading_tentacles_action_factory(
        flow_entities.ConfiguredActionDetails(
            id="action_init",
            action="apply_configuration",
            config={},
        ),
        trading_configuration,
    ).dsl_script


def _expected_copy_dsl_script(*, strategy_id: str, reference_market: str = "") -> str:
    return (
        f"copy_exchange_account(strategy_id={json.dumps(strategy_id)}, "
        f"reference_market={json.dumps(reference_market)}, reference_account='', account_copy_settings='{{}}')"
    )


def _assert_task_content_matches_actions(
    *,
    task: node_models.Task,
    expected_automation_id: str,
    expected_action_count: int,
) -> None:
    assert task.user_id == _TEST_WALLET_ADDRESS
    assert task.type == node_models.TaskType.EXECUTE_ACTIONS.value
    envelope = json.loads(task.content or "{}")
    assert "state" in envelope
    state = envelope["state"]
    assert state["automation"]["metadata"]["automation_id"] == expected_automation_id
    actions = state["automation"]["actions_dag"]["actions"]
    assert len(actions) == expected_action_count


class TestCreateAutomationExecutor:
    def test_strategy_reference_populates_init_metadata(self):
        strategy_id = "8b2c4410-5632-49a1-92ff-0192837465ab"
        version = "1.9.3"
        strategy_ref = protocol_models.StrategyReference(
            id=strategy_id,
            version=version,
            emit_signals=True,
        )
        idx = trading_tentacles_test_utils.index_trading_configuration(
            coins=[("BTC", 1.0)],
            rebalance_trigger_min_percent=5.0,
        )
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="strategy-automation",
                strategy_reference=strategy_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-strategy", payload=create_payload)

        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-1")
        stored = _stored_strategy_matching_reference(strategy_ref, idx)
        with (
            mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock,
            mock.patch(_STRATEGY_PROVIDER_INSTANCE_PATCH) as strategy_mock,
        ):
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        _assert_init_action_matches_minimal_account(
            init_action_details=actions[0],
            expected_automation_id="ua-strategy",
            account_id="acc-1",
            protocol_account=account,
            strategy_reference=strategy_ref,
        )

    def test_index_returns_init_and_index_action(self):
        idx = trading_tentacles_test_utils.index_trading_configuration(
            coins=[("BTC", 1.0)],
            rebalance_trigger_min_percent=5.0,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="index-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-idx", payload=create_payload)

        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-1")
        stored = _stored_strategy_matching_reference(strat_ref, idx)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        assert len(actions) == 2
        index_configuration = stored.configuration.actual_instance
        assert isinstance(index_configuration, protocol_models.TradingTentaclesConfiguration)
        main_action = actions[1]
        assert isinstance(main_action, flow_entities.DSLScriptActionDetails)
        assert actions[0].id == "action_init"
        assert main_action.id == trading_tentacles_test_utils.tentacle_action_id(
            index_trading.IndexTradingMode.get_name()
        )
        _assert_init_action_matches_minimal_account(
            init_action_details=actions[0],
            expected_automation_id="ua-idx",
            account_id="acc-1",
            protocol_account=account,
            strategy_reference=strat_ref,
        )
        assert main_action.dsl_script == _expected_trading_tentacles_dsl_script(
            trading_configuration=index_configuration,
        )
        assert len(main_action.dependencies) == 1
        assert main_action.dependencies[0].action_id == "action_init"

    def test_copy_returns_init_and_copy_action(self):
        copy_strategy_id = "copy-strategy"
        idx = protocol_models.CopyConfiguration(
            configuration_type=protocol_models.ActionConfigurationType.COPY,
            strategy_id=copy_strategy_id,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="copy-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-copy", payload=create_payload)

        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-1")
        stored = _stored_strategy_matching_reference(strat_ref, idx)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        assert len(actions) == 2
        assert actions[0].id == "action_init"
        assert actions[1].id == f"{protocol_models.ActionConfigurationType.COPY.value}_1"
        assert isinstance(actions[1], flow_entities.DSLScriptActionDetails)
        _assert_init_action_matches_minimal_account(
            init_action_details=actions[0],
            expected_automation_id="ua-copy",
            account_id="acc-1",
            protocol_account=account,
            strategy_reference=strat_ref,
        )
        assert actions[1].dsl_script == _expected_copy_dsl_script(
            strategy_id=copy_strategy_id,
            reference_market="USDT",
        )
        assert len(actions[1].dependencies) == 1
        assert actions[1].dependencies[0].action_id == "action_init"

    def test_signal_bot_returns_init_and_recall_when_relevant_for_context_action(self):
        signal_bot_configuration = protocol_models.SignalBotConfiguration(
            configuration_type=protocol_models.ActionConfigurationType.SIGNAL_BOT,
            sync_interval_with_open_trades_seconds=5.0,
            sync_interval_without_open_trades_seconds=10.0,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="signal-bot-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-signal-bot", payload=create_payload)

        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-1")
        stored = _stored_strategy_matching_reference(strat_ref, signal_bot_configuration)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        assert len(actions) == 2
        assert actions[0].id == "action_init"
        assert actions[1].id == f"{protocol_models.ActionConfigurationType.SIGNAL_BOT.value}_1"
        assert isinstance(actions[1], flow_entities.DSLScriptActionDetails)
        assert "recall_when_relevant_for_context(" in actions[1].dsl_script
        assert "return_remaining_time=True" in actions[1].dsl_script
        assert "grid_trading_mode" not in actions[1].dsl_script
        assert "dca_trading_mode" not in actions[1].dsl_script

    def test_copy_uses_strategy_reference_market(self):
        copy_strategy_id = "copy-strategy"
        copy_configuration = protocol_models.CopyConfiguration(
            configuration_type=protocol_models.ActionConfigurationType.COPY,
            strategy_id=copy_strategy_id,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="copy-automation-with-ref-market",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-copy-ref-market", payload=create_payload)

        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-1")
        stored = protocol_models.Strategy(
            id=strat_ref.id,
            version=strat_ref.version,
            name="Seeded automation strategy",
            reference_market="USDC",
            configuration=protocol_models.StrategyConfiguration(copy_configuration),
        )
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        assert len(actions) == 2
        assert isinstance(actions[1], flow_entities.DSLScriptActionDetails)
        assert actions[1].dsl_script == _expected_copy_dsl_script(
            strategy_id=copy_strategy_id,
            reference_market="USDC",
        )

    def test_grid_returns_init_and_grid_action(self):
        grid_configuration = trading_tentacles_test_utils.grid_trading_configuration()
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="grid-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-grid", payload=create_payload)

        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-1")
        stored = _stored_strategy_matching_reference(strat_ref, grid_configuration)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        assert len(actions) == 2
        assert isinstance(stored.configuration.actual_instance, protocol_models.TradingTentaclesConfiguration)
        main_action = actions[1]
        assert isinstance(main_action, flow_entities.DSLScriptActionDetails)
        assert actions[0].id == "action_init"
        assert main_action.id == trading_tentacles_test_utils.tentacle_action_id(
            grid_trading.GridTradingMode.get_name()
        )
        _assert_init_action_matches_minimal_account(
            init_action_details=actions[0],
            expected_automation_id="ua-grid",
            account_id="acc-1",
            protocol_account=account,
            strategy_reference=strat_ref,
        )
        assert main_action.dsl_script == _expected_trading_tentacles_dsl_script(
            trading_configuration=grid_configuration,
        )
        assert len(main_action.dependencies) == 1
        assert main_action.dependencies[0].action_id == "action_init"

    def test_generic_workflow_returns_init_and_chain(self):
        workflow_actions = [
            protocol_models.Action(
                id="w1",
                action_type="dsl",
                status=protocol_models.WorkflowStatus.PENDING,
                dsl="wait(1)",
            ),
            protocol_models.Action(
                id="w2",
                action_type="dsl",
                status=protocol_models.WorkflowStatus.PENDING,
                dsl="wait(2)",
            ),
        ]
        wf = protocol_models.GenericWorkflowConfiguration(
            configuration_type=protocol_models.ActionConfigurationType.GENERIC_WORKFLOW,
            actions=workflow_actions,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="workflow-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-wf", payload=create_payload)

        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-1")
        stored = _stored_strategy_matching_reference(strat_ref, wf)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        assert [action.id for action in actions] == ["action_init", "w1", "w2"]
        _assert_init_action_matches_minimal_account(
            init_action_details=actions[0],
            expected_automation_id="ua-wf",
            account_id="acc-1",
            protocol_account=account,
            strategy_reference=strat_ref,
        )
        first_workflow = actions[1]
        second_workflow = actions[2]
        assert isinstance(first_workflow, flow_entities.DSLScriptActionDetails)
        assert isinstance(second_workflow, flow_entities.DSLScriptActionDetails)
        assert first_workflow.dsl_script == "wait(1)"
        assert second_workflow.dsl_script == "wait(2)"
        assert len(first_workflow.dependencies) == 1
        assert first_workflow.dependencies[0].action_id == "action_init"
        assert len(second_workflow.dependencies) == 1
        assert second_workflow.dependencies[0].action_id == "w1"

    def test_market_making_returns_init_and_run_octobot_process(self):
        mf = protocol_models.MarketMakingConfiguration(
            configuration_type=protocol_models.ActionConfigurationType.MARKET_MAKING,
            pair_settings=[
                protocol_models.MarketMakingSymbolConfiguration(
                    trading_pair="BTC/USDT",
                    exchange="binanceus",
                    reference_price=[
                        protocol_models.MarketMakingReferencePair(
                            exchange="binanceus",
                            pair="BTC/USDT",
                        )
                    ],
                    min_spread=0.5,
                    max_spread=1.0,
                    bids_count=1,
                    asks_count=1,
                    orders_distribution=protocol_models.MarketMakingOrdersDistribution.LINEAR,
                    funds_distribution=protocol_models.MarketMakingFundsDistribution.FLAT,
                )
            ],
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="market-making-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-mm", payload=create_payload)

        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-1")
        stored = _stored_strategy_matching_reference(strat_ref, mf)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        assert len(actions) == 2
        market_making_configuration = stored.configuration.actual_instance
        assert isinstance(market_making_configuration, protocol_models.MarketMakingConfiguration)
        main_action = actions[1]
        assert isinstance(main_action, flow_entities.DSLScriptActionDetails)
        with mock.patch.object(
            action_details_factory.exchange_account_resolver,
            "get_exchange_config",
            return_value=account_executor_test_utils.exchange_config_payload(),
        ):
            expected_profile = action_details_factory.market_making_profile_data_factory(
                protocol_account=account,
                market_making_configuration=market_making_configuration,
                reference_market=stored.reference_market,
                user_id=_TEST_WALLET_ADDRESS,
                stored_strategy=stored,
                automation_id="ua-mm",
            )
            expected_exchange_auth = action_details_factory._exchange_auth_data_list_from_protocol_account(
                account,
                _TEST_WALLET_ADDRESS,
            )
        expected_profile_dict = expected_profile.to_dict(include_default_values=False)
        expected_exchange_auth_segment = dsl_interpreter.format_parameter_value(expected_exchange_auth)
        expected_dsl = (
            "run_octobot_process("
            f"{'ua-mm'!r}, "
            f"profile_data={dsl_interpreter.format_parameter_value(expected_profile_dict)}, "
            f"exchange_auth_data={expected_exchange_auth_segment}, "
            f"octobot_name={dsl_interpreter.format_parameter_value('market-making-automation')}, "
            f"{', '.join(action_details_factory._run_octobot_process_recall_kwarg_segments())})"
        )
        _assert_init_action_matches_minimal_account(
            init_action_details=actions[0],
            expected_automation_id="ua-mm",
            account_id="acc-1",
            protocol_account=account,
            strategy_reference=strat_ref,
        )
        assert main_action.id == f"{protocol_models.ActionConfigurationType.MARKET_MAKING.value}_1"
        assert len(main_action.dependencies) == 1
        assert main_action.dependencies[0].action_id == "action_init"
        assert main_action.dsl_script == expected_dsl
        assert expected_profile.crypto_currencies == []
        assert expected_profile_dict.get("crypto_currencies", []) == []
        assert (
            expected_profile_dict["tentacles"][0]["config"]["pair_settings"][0]["trading_pair"]
            == "BTC/USDT"
        )
        assert expected_profile_dict["tentacles"][0]["config"]["pair_settings"][0]["min_spread"] == 0.5
        assert expected_profile_dict["tentacles"][0]["config"]["pair_settings"][0]["max_spread"] == 1.0

    def test_market_making_run_octobot_process_uses_configuration_id_as_user_folder(self):
        configuration_automation_id = _DEFAULT_AUTOMATION_CONFIGURATION_ID
        mf = protocol_models.MarketMakingConfiguration(
            configuration_type=protocol_models.ActionConfigurationType.MARKET_MAKING,
            pair_settings=[
                protocol_models.MarketMakingSymbolConfiguration(
                    trading_pair="BTC/USDT",
                    exchange="binanceus",
                    reference_price=[
                        protocol_models.MarketMakingReferencePair(
                            exchange="binanceus",
                            pair="BTC/USDT",
                        )
                    ],
                    min_spread=0.5,
                    max_spread=1.0,
                    bids_count=1,
                    asks_count=1,
                    orders_distribution=protocol_models.MarketMakingOrdersDistribution.LINEAR,
                    funds_distribution=protocol_models.MarketMakingFundsDistribution.FLAT,
                )
            ],
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="mm-config-id-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
                automation_id=configuration_automation_id,
            ),
        )
        user_action = _user_action_with_context(action_id="ua-different-mm", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-1")
        stored = _stored_strategy_matching_reference(strat_ref, mf)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        main_action = actions[1]
        assert isinstance(main_action, flow_entities.DSLScriptActionDetails)
        assert main_action.dsl_script.startswith(f"run_octobot_process({configuration_automation_id!r},")
        assert account.id not in main_action.dsl_script.split(",", 1)[0]

    def test_dca_returns_init_and_dca_dsl(self):
        dca_configuration = trading_tentacles_test_utils.functional_dca_trading_configuration()
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="dca-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-dca", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-1")
        stored = _stored_strategy_matching_reference(strat_ref, dca_configuration)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        assert len(actions) == 2
        assert isinstance(stored.configuration.actual_instance, protocol_models.TradingTentaclesConfiguration)
        main_action = actions[1]
        assert isinstance(main_action, flow_entities.DSLScriptActionDetails)
        assert actions[0].id == "action_init"
        assert main_action.id == trading_tentacles_test_utils.tentacle_action_id(
            dca_trading.DCATradingMode.get_name()
        )
        _assert_init_action_matches_minimal_account(
            init_action_details=actions[0],
            expected_automation_id="ua-dca",
            account_id="acc-1",
            protocol_account=account,
            strategy_reference=strat_ref,
        )
        expected_dsl_script = _expected_trading_tentacles_dsl_script(
            trading_configuration=dca_configuration,
        )
        assert main_action.dsl_script == expected_dsl_script
        assert dca_trading.DCATradingMode.TRADING_PAIRS in expected_dsl_script
        assert "BTC/USDC" in expected_dsl_script
        assert "ETH/USDC" in expected_dsl_script
        assert dca_trading.TriggerMode.ALWAYS_TRIGGER_LONG.value in expected_dsl_script
        assert len(main_action.dependencies) == 1
        assert main_action.dependencies[0].action_id == "action_init"

    def test_maximum_evaluators_dca_returns_init_evaluators_strategy_and_dca(self):
        dca_configuration = trading_tentacles_test_utils.maximum_evaluators_trading_configuration()
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="maximum-evaluators-dca-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-max-eval-dca", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-1")
        stored = _stored_strategy_matching_reference(strat_ref, dca_configuration)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        assert len(actions) == 5
        actions_by_id = {action.id: action for action in actions}
        rsi_action_id = trading_tentacles_test_utils.tentacle_action_id(
            momentum_evaluator.RSIMomentumEvaluator.get_name()
        )
        ema_action_id = trading_tentacles_test_utils.tentacle_action_id(
            momentum_evaluator.EMAMomentumEvaluator.get_name()
        )
        strategy_action_id = trading_tentacles_test_utils.tentacle_action_id(
            mixed_strategies_evaluator.SimpleStrategyEvaluator.get_name()
        )
        dca_action_id = trading_tentacles_test_utils.tentacle_action_id(
            dca_trading.DCATradingMode.get_name()
        )
        assert set(actions_by_id) == {
            "action_init",
            rsi_action_id,
            ema_action_id,
            strategy_action_id,
            dca_action_id,
        }
        rsi_action = actions_by_id[rsi_action_id]
        ema_action = actions_by_id[ema_action_id]
        strategy_action = actions_by_id[strategy_action_id]
        dca_action = actions_by_id[dca_action_id]
        assert len(rsi_action.dependencies) == 1
        assert rsi_action.dependencies[0].action_id == "action_init"
        assert len(ema_action.dependencies) == 1
        assert ema_action.dependencies[0].action_id == "action_init"
        assert {dependency.action_id for dependency in strategy_action.dependencies} == {
            "action_init",
            rsi_action_id,
            ema_action_id,
        }
        assert {dependency.action_id for dependency in dca_action.dependencies} == {
            "action_init",
            strategy_action_id,
        }
        rsi_operator = str_util.camel_to_snake(
            momentum_evaluator.RSIMomentumEvaluator.get_name()
        )
        ema_operator = str_util.camel_to_snake(
            momentum_evaluator.EMAMomentumEvaluator.get_name()
        )
        assert f"{rsi_operator}(" in rsi_action.dsl_script
        assert (
            f"{momentum_evaluator.RSIMomentumEvaluator.PERIOD_LENGTH}=12"
            in rsi_action.dsl_script
        )
        assert "time_frames=['1h']" in rsi_action.dsl_script
        assert f"{ema_operator}(" in ema_action.dsl_script
        assert "simple_strategy_evaluator(" in strategy_action.dsl_script
        assert "_dynamic_dependencies=" in strategy_action.dsl_script
        assert "dag_reset_to_action_id='action_init'" in dca_action.dsl_script
        assert "time_frames=['1h']" in dca_action.dsl_script
        assert f"{dca_trading.DCATradingMode.TRADING_PAIRS}=[]" in dca_action.dsl_script
        assert "_dynamic_dependencies=" in dca_action.dsl_script

    def test_maximum_evaluators_dca_raises_when_multiple_strategies(self):
        duplicate_strategy = trading_tentacles_test_utils.simple_strategy_evaluator_configuration(
            time_frames=["1h"],
        )
        dca_configuration = trading_tentacles_test_utils.maximum_evaluators_trading_configuration(
            strategies=[duplicate_strategy, duplicate_strategy],
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="too-many-strategies-dca",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-too-many-strategies", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        stored = _stored_strategy_matching_reference(strat_ref, dca_configuration)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, _minimal_exchange_account(account_id="acc-1"))
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            with pytest.raises(node_errors.InvalidTradingTentaclesConfigurationError):
                executor._create_automation_actions(user_action)

    def test_maximum_evaluators_dca_raises_when_evaluators_without_strategy(self):
        dca_configuration = trading_tentacles_test_utils.maximum_evaluators_trading_configuration(
            strategies=[],
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="evaluators-without-strategy-dca",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-no-strategy", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        stored = _stored_strategy_matching_reference(strat_ref, dca_configuration)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, _minimal_exchange_account(account_id="acc-1"))
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            with pytest.raises(node_errors.InvalidTradingTentaclesConfigurationError):
                executor._create_automation_actions(user_action)

    def test_trading_tentacles_raises_when_strategies_without_evaluators(self):
        traded_symbols = ["BTC/USDC"]
        dca_configuration = trading_tentacles_test_utils.trading_tentacles_configuration(
            name=dca_trading.DCATradingMode.get_name(),
            config=trading_tentacles_test_utils.dca_tentacle_config(
                **{
                    dca_trading.DCATradingModeProducer.TRIGGER_MODE: (
                        dca_trading.TriggerMode.ALWAYS_TRIGGER_LONG.value
                    ),
                    dca_trading.DCATradingMode.TRADING_PAIRS: traded_symbols,
                }
            ),
            strategies=[
                trading_tentacles_test_utils.simple_strategy_evaluator_configuration(
                    time_frames=["1h"],
                )
            ],
            evaluators=[],
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="strategies-without-evaluators-dca",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(
            action_id="ua-strategies-without-evaluators",
            payload=create_payload,
        )
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        stored = _stored_strategy_matching_reference(strat_ref, dca_configuration)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, _minimal_exchange_account(account_id="acc-1"))
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            with pytest.raises(node_errors.InvalidTradingTentaclesConfigurationError):
                executor._create_automation_actions(user_action)

    def test_generic_process_returns_init_and_run_octobot_process(self):
        generic_process_configuration = protocol_models.GenericProcessConfiguration(
            configuration_type=protocol_models.ActionConfigurationType.GENERIC_PROCESS,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="generic-process-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-generic-process", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-1")
        stored = _stored_strategy_matching_reference(strat_ref, generic_process_configuration)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        assert len(actions) == 2
        main_action = actions[1]
        assert isinstance(main_action, flow_entities.DSLScriptActionDetails)
        with mock.patch.object(
            action_details_factory.exchange_account_resolver,
            "get_exchange_config",
            return_value=account_executor_test_utils.exchange_config_payload(),
        ):
            expected_exchange_auth = action_details_factory._exchange_auth_data_list_from_protocol_account(
                account,
                _TEST_WALLET_ADDRESS,
            )
        expected_dsl = (
            "run_octobot_process("
            f"{'ua-generic-process'!r}, user_id={_TEST_WALLET_ADDRESS!r}, sync_profile_id={strat_ref.id!r}, "
            f"sync_profile_version={strat_ref.version!r}, "
            f"exchange_auth_data={dsl_interpreter.format_parameter_value(expected_exchange_auth)}, "
            f"octobot_name={dsl_interpreter.format_parameter_value('generic-process-automation')}, "
            f"{', '.join(action_details_factory._run_octobot_process_recall_kwarg_segments())})"
        )
        _assert_init_action_matches_minimal_account(
            init_action_details=actions[0],
            expected_automation_id="ua-generic-process",
            account_id="acc-1",
            protocol_account=account,
            strategy_reference=strat_ref,
        )
        assert main_action.id == f"{protocol_models.ActionConfigurationType.GENERIC_PROCESS.value}_1"
        assert main_action.dsl_script == expected_dsl
        assert "profile_data" not in main_action.dsl_script

    def test_generic_process_with_empty_accounts_uses_metadata_init_without_exchange_auth(self):
        generic_process_configuration = protocol_models.GenericProcessConfiguration(
            configuration_type=protocol_models.ActionConfigurationType.GENERIC_PROCESS,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="generic-process-no-account",
                strategy_reference=strat_ref,
                account_id=None,
            ),
        )
        user_action = _user_action_with_context(
            action_id="ua-generic-process-no-account",
            payload=create_payload,
        )
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        stored = _stored_strategy_matching_reference(strat_ref, generic_process_configuration)
        with mock.patch(_STRATEGY_PROVIDER_INSTANCE_PATCH) as strategy_mock:
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        assert len(actions) == 2
        init_action = actions[0]
        assert init_action.id == "action_init"
        init_config = init_action.config
        metadata = init_config["automation"]["metadata"]
        assert metadata["automation_id"] == "ua-generic-process-no-account"
        assert metadata["strategy_id"] == strat_ref.id
        assert "exchange_account_details" not in init_config
        assert "exchange_account_elements" not in init_config["automation"]

        main_action = actions[1]
        assert isinstance(main_action, flow_entities.DSLScriptActionDetails)
        expected_dsl = (
            "run_octobot_process("
            f"{'ua-generic-process-no-account'!r}, user_id={_TEST_WALLET_ADDRESS!r}, "
            f"sync_profile_id={strat_ref.id!r}, sync_profile_version={strat_ref.version!r}, "
            f"octobot_name={dsl_interpreter.format_parameter_value('generic-process-no-account')}, "
            f"{', '.join(action_details_factory._run_octobot_process_recall_kwarg_segments())})"
        )
        assert main_action.dsl_script == expected_dsl
        assert "exchange_auth_data" not in main_action.dsl_script

    def test_non_generic_process_with_empty_accounts_raises(self):
        dca_configuration = trading_tentacles_test_utils.functional_dca_trading_configuration()
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="dca-no-account",
                strategy_reference=strat_ref,
                account_id=None,
            ),
        )
        user_action = _user_action_with_context(action_id="ua-dca-no-account", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        stored = _stored_strategy_matching_reference(strat_ref, dca_configuration)
        with mock.patch(_STRATEGY_PROVIDER_INSTANCE_PATCH) as strategy_mock:
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            with pytest.raises(node_errors.InvalidAutomationConfigurationError):
                executor._create_automation_actions(user_action)

    def test_generic_process_run_octobot_process_uses_configuration_id_as_user_folder(self):
        configuration_automation_id = _DEFAULT_AUTOMATION_CONFIGURATION_ID
        generic_process_configuration = protocol_models.GenericProcessConfiguration(
            configuration_type=protocol_models.ActionConfigurationType.GENERIC_PROCESS,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="generic-process-config-id-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
                automation_id=configuration_automation_id,
            ),
        )
        user_action = _user_action_with_context(action_id="ua-different-generic", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        stored = _stored_strategy_matching_reference(strat_ref, generic_process_configuration)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, _minimal_exchange_account(account_id="acc-1"))
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        main_action = actions[1]
        assert isinstance(main_action, flow_entities.DSLScriptActionDetails)
        assert main_action.dsl_script.startswith(f"run_octobot_process({configuration_automation_id!r},")
        assert "acc-1" not in main_action.dsl_script.split(",", 1)[0]

    def test_generic_process_simulated_account_emits_config_only_exchange_auth_data(self):
        generic_process_configuration = protocol_models.GenericProcessConfiguration(
            configuration_type=protocol_models.ActionConfigurationType.GENERIC_PROCESS,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="generic-process-simulated",
                strategy_reference=strat_ref,
                account_id="acc-sim",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-generic-process-sim", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-sim")
        stored = _stored_strategy_matching_reference(strat_ref, generic_process_configuration)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        main_action = actions[1]
        assert isinstance(main_action, flow_entities.DSLScriptActionDetails)
        assert "api_key" not in main_action.dsl_script
        assert "api_secret" not in main_action.dsl_script
        assert "binanceus" in main_action.dsl_script
        assert "sandboxed" in main_action.dsl_script

    def test_unknown_configuration_instance_type_raises(self):
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="unsupported-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-unsupported", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)

        stored = _stored_strategy_matching_reference(
            strat_ref,
            protocol_models.GenericProcessConfiguration(
                configuration_type=protocol_models.ActionConfigurationType.GENERIC_PROCESS,
            ),
        )
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock, mock.patch.object(
            create_automation_executor,
            "_get_strategy_configuration_instance",
            return_value=object(),
        ):
            _stub_account_provider(account_mock, _minimal_exchange_account(account_id="acc-1"))
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            with pytest.raises(node_errors.UnsupportedAutomationConfigurationTypeError):
                executor._create_automation_actions(user_action)

    def test_strategy_missing_raises_mapped_user_action_error_async(self):
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="missing-strategy-auto",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-missing-strategy", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)

        async def run_execute():
            with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
                _STRATEGY_PROVIDER_INSTANCE_PATCH,
            ) as strategy_mock:
                _stub_account_provider(
                    account_mock,
                    _minimal_exchange_account(account_id="acc-1"),
                )

                def _raise_missing(_wallet: str, strategy_id: str, _version: str):
                    raise collection_errors.ItemNotFoundError(strategy_id)

                strategy_mock.return_value.get_strategy_by_reference.side_effect = _raise_missing
                await executor.execute(user_action)

        with pytest.raises(node_errors.AutomationStrategyNotFoundError):
            asyncio.run(run_execute())
        provider_assertions.assert_user_action_terminal_state(
            user_action=user_action,
            expected_status=protocol_models.UserActionStatus.FAILED,
            result_channel="automation",
            expect_error_details=True,
            expected_error_message=protocol_models.AutomationActionResultErrorMessage.STRATEGY_NOT_FOUND,
        )

    def test_strategy_version_mismatch_raises_mapped_user_action_error_async(self):
        idx = trading_tentacles_test_utils.index_trading_configuration(
            coins=[("BTC", 1.0)],
            rebalance_trigger_min_percent=5.0,
        )
        strat_ref = _default_strategy_reference(version=_DEFAULT_STORED_STRATEGY_VERSION)
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="version-mismatch-auto",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-version-mismatch", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        async def run_execute():
            with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
                _STRATEGY_PROVIDER_INSTANCE_PATCH,
            ) as strategy_mock:
                _stub_account_provider(
                    account_mock,
                    _minimal_exchange_account(account_id="acc-1"),
                )
                strategy_mock.return_value.get_strategy_by_reference.side_effect = (
                    collection_errors.ItemVersionNotFoundError("version mismatch")
                )
                await executor.execute(user_action)

        with pytest.raises(node_errors.AutomationStrategyVersionMismatchError):
            asyncio.run(run_execute())
        provider_assertions.assert_user_action_terminal_state(
            user_action=user_action,
            expected_status=protocol_models.UserActionStatus.FAILED,
            result_channel="automation",
            expect_error_details=True,
            expected_error_message=protocol_models.AutomationActionResultErrorMessage.STRATEGY_VERSION_NOT_FOUND,
        )

    def test_create_automation_task_wraps_actions_in_state_envelope(self):
        automation_name = "named-automation"
        idx = trading_tentacles_test_utils.index_trading_configuration(
            coins=[("ETH", 1.0)],
            rebalance_trigger_min_percent=3.0,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name=automation_name,
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-task", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-1")
        stored = _stored_strategy_matching_reference(strat_ref, idx)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        resolved_automation_id, task = asyncio.run(executor._create_automation_task(user_action, actions))
        assert task.name == automation_name
        _assert_task_content_matches_actions(
            task=task,
            expected_automation_id=user_action.id,
            expected_action_count=2,
        )
        parsed = json.loads(task.content or "{}")
        action_dicts = parsed["state"]["automation"]["actions_dag"]["actions"]
        assert action_dicts[1]["dsl_script"] == _expected_trading_tentacles_dsl_script(
            trading_configuration=idx,
        )

    @pytest.mark.asyncio
    async def test_execute_builds_actions_and_stages_automation_task_for_workflow(self):
        idx = trading_tentacles_test_utils.index_trading_configuration(
            coins=[("BTC", 1.0)],
            rebalance_trigger_min_percent=5.0,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="execute-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-exec", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        stored = _stored_strategy_matching_reference(strat_ref, idx)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, _minimal_exchange_account(account_id="acc-1"))
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            await executor.execute(user_action)

        scheduled_task = executor.post_actions.to_create_automation_task
        assert scheduled_task is not None
        _assert_task_content_matches_actions(
            task=scheduled_task,
            expected_automation_id=user_action.id,
            expected_action_count=2,
        )
        provider_assertions.assert_user_action_terminal_state(
            user_action=user_action,
            expected_status=protocol_models.UserActionStatus.COMPLETED,
            result_channel="automation",
            expect_error_details=False,
        )
        inner = user_action.result.actual_instance
        assert isinstance(inner, protocol_models.AutomationActionResult)
        assert inner.created_automation_id == scheduled_task.id

    @pytest.mark.asyncio
    async def test_execute_dca_builds_actions_and_stages_automation_task_for_workflow(self):
        dca_configuration = trading_tentacles_test_utils.functional_dca_trading_configuration()
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="execute-dca-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-dca-exec", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        stored = _stored_strategy_matching_reference(strat_ref, dca_configuration)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, _minimal_exchange_account(account_id="acc-1"))
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            await executor.execute(user_action)

        scheduled_task = executor.post_actions.to_create_automation_task
        assert scheduled_task is not None
        _assert_task_content_matches_actions(
            task=scheduled_task,
            expected_automation_id=user_action.id,
            expected_action_count=2,
        )
        provider_assertions.assert_user_action_terminal_state(
            user_action=user_action,
            expected_status=protocol_models.UserActionStatus.COMPLETED,
            result_channel="automation",
            expect_error_details=False,
        )
        inner = user_action.result.actual_instance
        assert isinstance(inner, protocol_models.AutomationActionResult)
        assert inner.created_automation_id == scheduled_task.id

    def test_configuration_id_used_for_automation_identity(self):
        configuration_automation_id = _DEFAULT_AUTOMATION_CONFIGURATION_ID
        idx = trading_tentacles_test_utils.index_trading_configuration(
            coins=[("BTC", 1.0)],
            rebalance_trigger_min_percent=5.0,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="config-id-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
                automation_id=configuration_automation_id,
            ),
        )
        user_action = _user_action_with_context(action_id="ua-different", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        account = _minimal_exchange_account(account_id="acc-1")
        stored = _stored_strategy_matching_reference(strat_ref, idx)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, account)
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        _assert_init_action_matches_minimal_account(
            init_action_details=actions[0],
            expected_automation_id=configuration_automation_id,
            account_id="acc-1",
            protocol_account=account,
            strategy_reference=strat_ref,
        )
        resolved_automation_id, task = asyncio.run(executor._create_automation_task(user_action, actions))
        assert resolved_automation_id == configuration_automation_id
        assert task.id == configuration_automation_id
        _assert_task_content_matches_actions(
            task=task,
            expected_automation_id=configuration_automation_id,
            expected_action_count=2,
        )

    @pytest.mark.asyncio
    async def test_execute_uses_configuration_id_for_created_automation_id(self):
        configuration_automation_id = _DEFAULT_AUTOMATION_CONFIGURATION_ID
        idx = trading_tentacles_test_utils.index_trading_configuration(
            coins=[("BTC", 1.0)],
            rebalance_trigger_min_percent=5.0,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="execute-config-id-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
                automation_id=configuration_automation_id,
            ),
        )
        user_action = _user_action_with_context(action_id="ua-different-exec", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        stored = _stored_strategy_matching_reference(strat_ref, idx)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, _minimal_exchange_account(account_id="acc-1"))
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            await executor.execute(user_action)

        scheduled_task = executor.post_actions.to_create_automation_task
        assert scheduled_task is not None
        assert scheduled_task.id == configuration_automation_id
        inner = user_action.result.actual_instance
        assert isinstance(inner, protocol_models.AutomationActionResult)
        assert inner.created_automation_id == configuration_automation_id

    def test_missing_configuration_id_keeps_legacy_identity_split(self):
        idx = trading_tentacles_test_utils.index_trading_configuration(
            coins=[("BTC", 1.0)],
            rebalance_trigger_min_percent=5.0,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="legacy-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-legacy", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        stored = _stored_strategy_matching_reference(strat_ref, idx)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock:
            _stub_account_provider(account_mock, _minimal_exchange_account(account_id="acc-1"))
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            actions = executor._create_automation_actions(user_action)

        _assert_init_action_matches_minimal_account(
            init_action_details=actions[0],
            expected_automation_id=user_action.id,
            account_id="acc-1",
            protocol_account=_minimal_exchange_account(account_id="acc-1"),
            strategy_reference=strat_ref,
        )
        _resolved_automation_id, task = asyncio.run(executor._create_automation_task(user_action, actions))
        assert task.id != user_action.id
        _assert_task_content_matches_actions(
            task=task,
            expected_automation_id=user_action.id,
            expected_action_count=2,
        )

    def test_invalid_configuration_id_rejects_non_uuid(self):
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="invalid-id-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
                automation_id="not-a-uuid",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-invalid", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        with pytest.raises(node_errors.InvalidAutomationIdError, match="valid UUID"):
            executor._create_automation_actions(user_action)

    @pytest.mark.parametrize(
        "invalid_automation_id",
        [
            "741CE171-DAC9-40BE-83DC-B443C0EAF0E2",
            "741ce171dac940be83dcb443c0eaf0e2",
        ],
    )
    def test_invalid_configuration_id_rejects_non_canonical_uuid(self, invalid_automation_id: str):
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="non-canonical-id-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
                automation_id=invalid_automation_id,
            ),
        )
        user_action = _user_action_with_context(action_id="ua-non-canonical", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        with pytest.raises(
            node_errors.InvalidAutomationIdError,
            match="canonical lowercase UUID",
        ):
            executor._create_automation_actions(user_action)

    @pytest.mark.asyncio
    async def test_execute_fails_with_invalid_configuration_id(self):
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="invalid-id-execute",
                strategy_reference=strat_ref,
                account_id="acc-1",
                automation_id="not-a-uuid",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-invalid-exec", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        with pytest.raises(node_errors.InvalidAutomationIdError):
            await executor.execute(user_action)
        provider_assertions.assert_user_action_terminal_state(
            user_action=user_action,
            expected_status=protocol_models.UserActionStatus.FAILED,
            result_channel="automation",
            expect_error_details=True,
            expected_error_message=protocol_models.AutomationActionResultErrorMessage.INVALID_AUTOMATION_ID,
        )


class TestCreateAutomationActionExecutorRecordNewAutomationCreated:
    @pytest.mark.asyncio
    async def test_calls_record_new_automation_created_on_success(self):
        idx = trading_tentacles_test_utils.index_trading_configuration(
            coins=[("BTC", 1.0)],
            rebalance_trigger_min_percent=5.0,
        )
        strat_ref = _default_strategy_reference()
        create_payload = protocol_models.CreateAutomationConfiguration(
            action_type=protocol_models.UserActionType.AUTOMATION_CREATE,
            configuration=_automation_configuration(
                name="metrics-automation",
                strategy_reference=strat_ref,
                account_id="acc-1",
            ),
        )
        user_action = _user_action_with_context(action_id="ua-metrics", payload=create_payload)
        executor = create_automation_executor.CreateAutomationActionExecutor(_TEST_WALLET_ADDRESS)
        stored = _stored_strategy_matching_reference(strat_ref, idx)
        with mock.patch(_ACCOUNT_PROVIDER_INSTANCE_PATCH) as account_mock, mock.patch(
            _STRATEGY_PROVIDER_INSTANCE_PATCH,
        ) as strategy_mock, mock.patch(
            "octobot.community.node_journal.record_new_automation_created_from_strategy",
        ) as record_new_automation_mock:
            _stub_account_provider(account_mock, _minimal_exchange_account(account_id="acc-1"))
            strategy_mock.return_value.get_strategy_by_reference.return_value = stored
            await executor.execute(user_action)
        record_new_automation_mock.assert_called_once_with(
            user_action.id,
            stored,
            user_action_id="ua-metrics",
        )
