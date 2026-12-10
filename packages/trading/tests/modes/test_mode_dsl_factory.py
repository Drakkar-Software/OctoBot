#  Drakkar-Software OctoBot-Trading
#  Copyright (c) Drakkar-Software, All rights reserved.
#
#  This library is free software; you can redistribute it and/or
#  modify it under the terms of the GNU Lesser General Public
#  License as published by the Free Software Foundation; either
#  version 3.0 of the License, or (at your option) any later version.
#
#  This library is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
#  Lesser General Public License for more details.
#
#  You should have received a copy of the GNU Lesser General Public
#  License along with this library.
import datetime
import json
import pytest
import mock

import octobot_commons.configuration.user_inputs as user_inputs
import octobot_commons.dsl_interpreter as dsl_interpreter
import octobot_commons.enums as common_enums
import octobot_commons.errors as commons_errors
import octobot_commons.str_util as str_util

import octobot_evaluators.enums as evaluators_enums
import octobot_evaluators.util.evaluator_result as evaluator_result
import octobot_trading.modes.mode_dsl_factory as trading_mode_dsl_factory


pytestmark = pytest.mark.asyncio

_TENTACLE_TYPE = common_enums.UserInputTentacleTypes.TRADING_MODE.value


def _make_user_input(
    name,
    input_type,
    def_val,
    value=None,
    title=None,
    parent_input_name=None,
):
    return user_inputs.UserInput(
        name=name,
        input_type=input_type,
        value=value if value is not None else def_val,
        def_val=def_val,
        tentacle_type=_TENTACLE_TYPE,
        tentacle_name="FakeMode",
        title=title,
        parent_input_name=parent_input_name,
    )


class FakeTradingModeAlpha:
    ENABLE_INITIAL_PORTFOLIO_OPTIMIZATION_BY_DEFAULT = True

    @classmethod
    def get_name(cls) -> str:
        return "FakeTradingModeAlpha"

    @classmethod
    def create_local_instance(cls, config, tentacles_setup_config, loaded_config):
        instance = mock.Mock()
        instance.synchronous_execution = False

        def init_user_inputs(inputs):
            inputs["skip_str"] = "not a UserInput"
            inputs["nested"] = _make_user_input(
                "Nested",
                common_enums.UserInputTypes.TEXT.value,
                "x",
                parent_input_name="parent",
            )
            inputs["top_int"] = _make_user_input(
                "Top Level Int",
                common_enums.UserInputTypes.INT.value,
                0,
                title="Integer setting",
            )
            inputs["top_float_enum"] = _make_user_input(
                "Top Float",
                common_enums.UserInputTypes.FLOAT,
                1.5,
            )

        instance.init_user_inputs = init_user_inputs
        return instance


class FakeTradingModeBeta:
    ENABLE_INITIAL_PORTFOLIO_OPTIMIZATION_BY_DEFAULT = True

    @classmethod
    def get_name(cls) -> str:
        return "FakeTradingModeBeta"

    @classmethod
    def create_local_instance(cls, config, tentacles_setup_config, loaded_config):
        instance = mock.Mock()
        instance.synchronous_execution = False
        instance.init_user_inputs = lambda inputs: None
        return instance


class FakeTradingModeWithDslDeps(FakeTradingModeAlpha):
    @classmethod
    def get_dsl_dependencies(cls, trading_config, config, previous_state):
        return [dsl_interpreter.InterpreterDependency()]


class FakeTradingModeWithConfiguredSymbols(FakeTradingModeAlpha):
    @classmethod
    def get_tentacle_config_traded_symbols(cls, trading_config, reference_market):
        return ["BTC/USDT", "ETH/USDT"]


class FakeTradingModeWithoutConfiguredSymbols(FakeTradingModeAlpha):
    @classmethod
    def get_tentacle_config_traded_symbols(cls, trading_config, reference_market):
        return []


class FakeTradingModeOptOff(FakeTradingModeAlpha):
    ENABLE_INITIAL_PORTFOLIO_OPTIMIZATION_BY_DEFAULT = False

    @classmethod
    def get_name(cls) -> str:
        return "FakeTradingModeOptOff"


def _trading_mode_mock(
    *,
    waiting_time=3600.0,
    dsl_state=None,
    supports_portfolio_optimization=False,
    name="MockTradingMode",
):
    m = mock.Mock()
    m.manual_trigger = mock.AsyncMock()
    m.get_time_before_next_execution = mock.Mock(return_value=waiting_time)
    m.get_dsl_state = mock.Mock(return_value={} if dsl_state is None else dsl_state)
    m.should_honor_dsl_waiting_interval_on_recall = mock.Mock(return_value=False)
    m.get_dsl_recall_reset_to_action_id = mock.Mock(return_value=None)
    m.SUPPORTS_INITIAL_PORTFOLIO_OPTIMIZATION = supports_portfolio_optimization
    m.get_name = mock.Mock(return_value=name)
    return m


_SKIP_LOG_FORMAT = (
    "Skipping trading mode trigger while waiting interval remains "
    "(mode=%s, exchange=%s, symbol=%s, remaining_seconds=%s, next_accepted_at=%s)"
)


def _last_execution_result_dict(*, waiting_time: float, last_execution_time: float):
    return {
        dsl_interpreter.ReCallingOperatorResultKeys.WAITING_TIME.value: waiting_time,
        dsl_interpreter.ReCallingOperatorResultKeys.LAST_EXECUTION_TIME.value: last_execution_time,
    }


_TEST_MATRIX_ID = "test-matrix-id"


def _operator_with_exchange_manager(matrix_id=_TEST_MATRIX_ID):
    exchange_manager = mock.Mock()
    exchange_manager.exchange_name = "binance"
    op_cls = trading_mode_dsl_factory.create_trading_mode_operator(
        FakeTradingModeBeta,
        exchange_manager,
        {"profile": True},
        matrix_id,
    )
    return op_cls(), exchange_manager


class TestGetTradingModeSymbols:
    def test_returns_configured_symbols_when_available(self):
        operator, exchange_manager = _operator_with_exchange_manager()
        symbols = operator._get_trading_mode_symbols(
            FakeTradingModeWithConfiguredSymbols,
            {},
            exchange_manager,
        )
        assert symbols == ["BTC/USDT", "ETH/USDT"]

    def test_falls_back_to_dynamic_dependency_symbols(self):
        operator, exchange_manager = _operator_with_exchange_manager()
        symbols = operator._get_trading_mode_symbols(
            FakeTradingModeWithoutConfiguredSymbols,
            {
                dsl_interpreter.DynamicDependenciesOperatorMixin.DYNAMIC_DEPENDENCIES_KEY: [
                    {
                        "operator_name": "strategy_evaluator_a",
                        "result": {
                            "eval_note": 1,
                            "symbol": "BTC/USDC",
                            "time_frame": "1h",
                            "evaluator_name": "StrategyA",
                            "evaluator_type": evaluators_enums.EvaluatorMatrixTypes.STRATEGIES.value,
                            "cryptocurrency": "BTC",
                        },
                    },
                    {
                        "operator_name": "strategy_evaluator_b",
                        "result": {
                            "eval_note": -1,
                            "symbol": "ETH/USDC",
                            "time_frame": "1h",
                            "evaluator_name": "StrategyB",
                            "evaluator_type": evaluators_enums.EvaluatorMatrixTypes.STRATEGIES.value,
                            "cryptocurrency": "ETH",
                        },
                    },
                ],
            },
            exchange_manager,
        )
        assert symbols == ["BTC/USDC", "ETH/USDC"]

    def test_returns_empty_when_no_configured_or_dynamic_dependency_symbols(self):
        operator, exchange_manager = _operator_with_exchange_manager()
        exchange_manager.exchange_config.traded_symbol_pairs = ["ADA/USDT"]
        symbols = operator._get_trading_mode_symbols(
            FakeTradingModeWithoutConfiguredSymbols,
            {},
            exchange_manager,
        )
        assert symbols == []


class TestCreateOperatorParametersFromUserInputs:
    def test_empty(self):
        assert trading_mode_dsl_factory._create_operator_parameters_from_user_inputs({}) == []

    def test_skips_non_user_input(self):
        created = {"x": "skip", "y": 3}
        assert trading_mode_dsl_factory._create_operator_parameters_from_user_inputs(created) == []

    def test_skips_nested(self):
        created = {
            "n": _make_user_input(
                "child",
                common_enums.UserInputTypes.BOOLEAN.value,
                False,
                parent_input_name="root",
            ),
        }
        assert trading_mode_dsl_factory._create_operator_parameters_from_user_inputs(created) == []

    def test_top_level_string_input_type(self):
        ui = _make_user_input(
            "My Setting Name",
            common_enums.UserInputTypes.TEXT.value,
            "d",
            title="Shown title",
        )
        params = trading_mode_dsl_factory._create_operator_parameters_from_user_inputs({"a": ui})
        assert len(params) == 1
        p = params[0]
        assert p.name == user_inputs.sanitize_user_input_name(ui.name)
        assert p.type == common_enums.DslValueType.TEXT.value
        assert p.default == "d"
        assert p.description == "Shown title"
        assert p.required is False

    def test_top_level_enum_input_type(self):
        ui = _make_user_input(
            "float_param",
            common_enums.UserInputTypes.FLOAT,
            2.0,
        )
        params = trading_mode_dsl_factory._create_operator_parameters_from_user_inputs({"f": ui})
        assert len(params) == 1
        assert params[0].type == common_enums.DslValueType.NUMBER.value
        assert params[0].default == 2.0
        assert params[0].description == "float_param"


class TestCreateTradingModeOperatorParameters:
    def test_derives_parameters_from_init_user_inputs(self):
        params = trading_mode_dsl_factory._create_trading_mode_operator_parameters(
            FakeTradingModeAlpha,
            {"bot": True},
        )
        names = {p.name for p in params}
        assert "Top_Level_Int" in names
        assert "Top_Float" in names
        assert "Nested" not in names
        assert trading_mode_dsl_factory.ENABLE_INITIAL_PORTFOLIO_OPTIMIZATION not in names
        int_param = next(p for p in params if p.name == "Top_Level_Int")
        assert int_param.type == common_enums.DslValueType.NUMBER.value
        assert int_param.description == "Integer setting"


class TestGetTradingModeMetaParameters:
    def test_enable_initial_portfolio_optimization_parameter(self):
        OpCls = trading_mode_dsl_factory.create_trading_mode_operator(
            FakeTradingModeAlpha,
            mock.Mock(),
            {},
        )
        meta = OpCls.get_trading_mode_meta_parameters()
        assert len(meta) == 2
        meta_by_name = {parameter.name: parameter for parameter in meta}
        p = meta_by_name[trading_mode_dsl_factory.ENABLE_INITIAL_PORTFOLIO_OPTIMIZATION]
        assert p.type == common_enums.DslValueType.BOOLEAN.value
        assert p.default is True
        assert p.required is False
        assert "initial portfolio optimization" in p.description.lower()

    def test_enable_initial_portfolio_optimization_default_false_when_mode_disables(self):
        OpCls = trading_mode_dsl_factory.create_trading_mode_operator(
            FakeTradingModeOptOff,
            mock.Mock(),
            {},
        )
        meta_by_name = {
            parameter.name: parameter for parameter in OpCls.get_trading_mode_meta_parameters()
        }
        p = meta_by_name[trading_mode_dsl_factory.ENABLE_INITIAL_PORTFOLIO_OPTIMIZATION]
        assert p.default is False


class TestCreateTradingModeOperator:
    def test_name_metadata_and_context_getters(self):
        em = mock.Mock()
        cfg = {"x": 1}
        OpCls = trading_mode_dsl_factory.create_trading_mode_operator(
            FakeTradingModeAlpha,
            em,
            cfg,
        )
        assert OpCls.get_name() == str_util.camel_to_snake(FakeTradingModeAlpha.get_name())
        assert FakeTradingModeAlpha.get_name() in OpCls.DESCRIPTION
        assert OpCls.EXAMPLE == f"{OpCls.get_name()}()"
        op = OpCls()
        assert op.get_exchange_manager() is em
        assert op.get_trading_mode_class() is FakeTradingModeAlpha
        assert op.get_config() is cfg


class TestGetParameters:
    def test_lazy_list_stable_across_calls(self):
        OpCls = trading_mode_dsl_factory.create_trading_mode_operator(
            FakeTradingModeAlpha,
            mock.Mock(),
            {},
        )
        first = OpCls.get_parameters()
        second = OpCls.get_parameters()
        assert [p.name for p in first] == [p.name for p in second]
        trading_param_names = {
            p.name
            for p in first
            if p.name != dsl_interpreter.ReCallableOperatorMixin.LAST_EXECUTION_RESULT_KEY
        }
        assert trading_param_names == {
            "Top_Level_Int",
            "Top_Float",
            trading_mode_dsl_factory.ENABLE_INITIAL_PORTFOLIO_OPTIMIZATION,
            trading_mode_dsl_factory.DAG_RESET_TO_ACTION_ID,
            dsl_interpreter.DynamicDependenciesOperatorMixin.DYNAMIC_DEPENDENCIES_KEY,
        }
        assert sum(
            1 for p in first if p.name == dsl_interpreter.ReCallableOperatorMixin.LAST_EXECUTION_RESULT_KEY
        ) == 1


class TestGetResultsSummary:
    def test_empty_and_no_last_execution_result(self):
        OpCls = trading_mode_dsl_factory.create_trading_mode_operator(
            FakeTradingModeBeta,
            None,
            {},
        )
        op = OpCls()
        summary = op.get_results_summary([])
        inner = summary[dsl_interpreter.ReCallingOperatorResult.__name__]
        assert inner["last_execution_result"][
            dsl_interpreter.ReCallingOperatorResultKeys.WAITING_TIME.value
        ] is None
        assert inner["last_execution_result"][
            dsl_interpreter.ReCallingOperatorResultKeys.LAST_EXECUTION_TIME.value
        ] is None

        no_payload = dsl_interpreter.ReCallingOperatorResult(last_execution_result=None)
        summary2 = op.get_results_summary([no_payload])
        inner2 = summary2[dsl_interpreter.ReCallingOperatorResult.__name__]
        assert inner2["last_execution_result"][
            dsl_interpreter.ReCallingOperatorResultKeys.WAITING_TIME.value
        ] is None

    def test_picks_minimum_waiting_time(self):
        OpCls = trading_mode_dsl_factory.create_trading_mode_operator(
            FakeTradingModeBeta,
            None,
            {},
        )
        op = OpCls()
        r1 = dsl_interpreter.ReCallingOperatorResult(
            last_execution_result={
                dsl_interpreter.ReCallingOperatorResultKeys.WAITING_TIME.value: 30.0,
                dsl_interpreter.ReCallingOperatorResultKeys.LAST_EXECUTION_TIME.value: 100.0,
            },
        )
        r2 = dsl_interpreter.ReCallingOperatorResult(
            last_execution_result={
                dsl_interpreter.ReCallingOperatorResultKeys.WAITING_TIME.value: 10.0,
                dsl_interpreter.ReCallingOperatorResultKeys.LAST_EXECUTION_TIME.value: 200.0,
            },
        )
        summary = op.get_results_summary([r1, r2])
        inner = summary[dsl_interpreter.ReCallingOperatorResult.__name__]["last_execution_result"]
        assert inner[dsl_interpreter.ReCallingOperatorResultKeys.WAITING_TIME.value] == 10.0
        assert inner[dsl_interpreter.ReCallingOperatorResultKeys.LAST_EXECUTION_TIME.value] == 200.0

    def test_merged_state_last_wins(self):
        OpCls = trading_mode_dsl_factory.create_trading_mode_operator(
            FakeTradingModeBeta,
            None,
            {},
        )
        op = OpCls()
        r1 = dsl_interpreter.ReCallingOperatorResult(
            last_execution_result={
                dsl_interpreter.ReCallingOperatorResultKeys.WAITING_TIME.value: 5.0,
                dsl_interpreter.ReCallingOperatorResultKeys.LAST_EXECUTION_TIME.value: 1.0,
                trading_mode_dsl_factory.STATE_KEY: {
                    "custom": "first",
                    "other": "a",
                },
            },
        )
        r2 = dsl_interpreter.ReCallingOperatorResult(
            last_execution_result={
                dsl_interpreter.ReCallingOperatorResultKeys.WAITING_TIME.value: 4.0,
                dsl_interpreter.ReCallingOperatorResultKeys.LAST_EXECUTION_TIME.value: 2.0,
                trading_mode_dsl_factory.STATE_KEY: {
                    "custom": "second",
                    "other2": "b",
                },
            },
        )
        r3 = dsl_interpreter.ReCallingOperatorResult(
            last_execution_result={
                dsl_interpreter.ReCallingOperatorResultKeys.WAITING_TIME.value: 10.0,
                dsl_interpreter.ReCallingOperatorResultKeys.LAST_EXECUTION_TIME.value: 3.0,
                trading_mode_dsl_factory.STATE_KEY: {
                    "custom": "second",
                    "other3": "cc",
                },
            },
        )
        summary = op.get_results_summary([r1, r2, r3])
        inner = summary[dsl_interpreter.ReCallingOperatorResult.__name__]["last_execution_result"]
        assert inner[dsl_interpreter.ReCallingOperatorResultKeys.WAITING_TIME.value] == 4.0
        assert inner[dsl_interpreter.ReCallingOperatorResultKeys.LAST_EXECUTION_TIME.value] == 2.0
        assert json.loads(inner[trading_mode_dsl_factory.STATE_KEY]) == {
            "custom": "second",
            "other": "a",
            "other2": "b",
            "other3": "cc",
        }


class TestGetDependencies:
    def test_merges_super_and_trading_mode(self):
        base_dep = dsl_interpreter.InterpreterDependency()
        local_dep = dsl_interpreter.InterpreterDependency()
        OpCls = trading_mode_dsl_factory.create_trading_mode_operator(
            FakeTradingModeWithDslDeps,
            None,
            {"global": True},
        )
        op = OpCls()
        with mock.patch(
            "octobot_commons.dsl_interpreter.operator.Operator.get_dependencies",
            mock.Mock(return_value=[base_dep]),
        ):
            with mock.patch.object(
                op,
                "get_computed_value_by_parameter",
                mock.Mock(return_value={"param": 1}),
            ):
                with mock.patch.object(
                    FakeTradingModeWithDslDeps,
                    "get_dsl_dependencies",
                    mock.Mock(return_value=[local_dep]),
                ) as gdd:
                    deps = op.get_dependencies()
                    gdd.assert_called_once_with({"param": 1}, {"global": True}, None)
        assert deps == [base_dep, local_dep]

    def test_includes_symbol_dependencies_from_dynamic_dependencies(self):
        OpCls = trading_mode_dsl_factory.create_trading_mode_operator(
            FakeTradingModeWithDslDeps,
            None,
            {},
        )
        operator = OpCls()
        with mock.patch(
            "octobot_commons.dsl_interpreter.operator.Operator.get_dependencies",
            mock.Mock(return_value=[]),
        ):
            with mock.patch.object(
                operator,
                "get_computed_value_by_parameter",
                mock.Mock(
                    return_value={
                        dsl_interpreter.DynamicDependenciesOperatorMixin.DYNAMIC_DEPENDENCIES_KEY: [
                            {
                                "operator_name": "strategy_evaluator_a",
                                "result": {
                                    "eval_note": 1,
                                    "symbol": "BTC/USDC",
                                    "time_frame": "1h",
                                    "evaluator_name": "StrategyA",
                                    "evaluator_type": evaluators_enums.EvaluatorMatrixTypes.STRATEGIES.value,
                                    "cryptocurrency": "BTC",
                                },
                            },
                            {
                                "operator_name": "strategy_evaluator_b",
                                "result": {
                                    "eval_note": -1,
                                    "symbol": "ETH/USDC",
                                    "time_frame": "1h",
                                    "evaluator_name": "StrategyB",
                                    "evaluator_type": evaluators_enums.EvaluatorMatrixTypes.STRATEGIES.value,
                                    "cryptocurrency": "ETH",
                                },
                            },
                        ],
                    }
                ),
            ):
                with mock.patch.object(
                    FakeTradingModeWithDslDeps,
                    "get_dsl_dependencies",
                    mock.Mock(return_value=[]),
                ):
                    dependencies = operator.get_dependencies()
        assert dependencies == [
            trading_mode_dsl_factory.trading_dsl.SymbolDependency(symbol="BTC/USDC"),
            trading_mode_dsl_factory.trading_dsl.SymbolDependency(symbol="ETH/USDC"),
        ]

    def test_deduplicates_symbol_dependencies_from_dynamic_dependencies(self):
        existing_symbol_dependency = trading_mode_dsl_factory.trading_dsl.SymbolDependency(
            symbol="BTC/USDC"
        )
        OpCls = trading_mode_dsl_factory.create_trading_mode_operator(
            FakeTradingModeWithDslDeps,
            None,
            {},
        )
        operator = OpCls()
        with mock.patch(
            "octobot_commons.dsl_interpreter.operator.Operator.get_dependencies",
            mock.Mock(return_value=[]),
        ):
            with mock.patch.object(
                operator,
                "get_computed_value_by_parameter",
                mock.Mock(
                    return_value={
                        dsl_interpreter.DynamicDependenciesOperatorMixin.DYNAMIC_DEPENDENCIES_KEY: [
                            {
                                "operator_name": "strategy_evaluator_a",
                                "result": {
                                    "eval_note": 1,
                                    "symbol": "BTC/USDC",
                                    "time_frame": "1h",
                                    "evaluator_name": "StrategyA",
                                    "evaluator_type": evaluators_enums.EvaluatorMatrixTypes.STRATEGIES.value,
                                    "cryptocurrency": "BTC",
                                },
                            },
                            {
                                "operator_name": "strategy_evaluator_b",
                                "result": {
                                    "eval_note": -1,
                                    "symbol": "BTC/USDC",
                                    "time_frame": "1h",
                                    "evaluator_name": "StrategyB",
                                    "evaluator_type": evaluators_enums.EvaluatorMatrixTypes.STRATEGIES.value,
                                    "cryptocurrency": "BTC",
                                },
                            },
                        ],
                    }
                ),
            ):
                with mock.patch.object(
                    FakeTradingModeWithDslDeps,
                    "get_dsl_dependencies",
                    mock.Mock(return_value=[existing_symbol_dependency]),
                ):
                    dependencies = operator.get_dependencies()
        assert dependencies == [existing_symbol_dependency]


class TestCreateAllTradingModeOperators:
    def test_builds_one_operator_per_trading_mode_class(self):
        with mock.patch(
            "octobot_trading.modes.mode_dsl_factory.modes_factory.get_all_concrete_trading_mode_classes",
            return_value=(FakeTradingModeAlpha, FakeTradingModeBeta),
        ):
            ops = trading_mode_dsl_factory.create_all_trading_mode_operators(
                mock.sentinel.em,
                {"c": 2},
                _TEST_MATRIX_ID,
            )
        assert len(ops) == 2
        names = {cls.get_name() for cls in ops}
        assert names == {
            str_util.camel_to_snake(FakeTradingModeAlpha.get_name()),
            str_util.camel_to_snake(FakeTradingModeBeta.get_name()),
        }
        modes_wrapped = {op_cls().get_trading_mode_class() for op_cls in ops}
        assert modes_wrapped == {FakeTradingModeAlpha, FakeTradingModeBeta}
        for op_cls in ops:
            inst = op_cls()
            assert inst.get_exchange_manager() is mock.sentinel.em
            assert inst.get_config() == {"c": 2}
            assert inst.get_matrix_id() == _TEST_MATRIX_ID


class TestPreCompute:
    async def test_raises_when_exchange_manager_is_none(self):
        OpCls = trading_mode_dsl_factory.create_trading_mode_operator(
            FakeTradingModeBeta,
            None,
            {},
            _TEST_MATRIX_ID,
        )
        op = OpCls()
        with mock.patch.object(
            dsl_interpreter.PreComputingCallOperator,
            "pre_compute",
            new_callable=mock.AsyncMock,
        ):
            with pytest.raises(commons_errors.DSLInterpreterError) as excinfo:
                await op.pre_compute()
        assert "Exchange manager is required" in str(excinfo.value)

    async def test_raises_when_matrix_id_is_none(self):
        OpCls = trading_mode_dsl_factory.create_trading_mode_operator(
            FakeTradingModeBeta,
            mock.Mock(),
            {},
            None,
        )
        op = OpCls()
        with mock.patch.object(
            dsl_interpreter.PreComputingCallOperator,
            "pre_compute",
            new_callable=mock.AsyncMock,
        ):
            with pytest.raises(commons_errors.DSLInterpreterError) as excinfo:
                await op.pre_compute()
        assert "Matrix id is required" in str(excinfo.value)

    async def test_seeds_matrix_from_dynamic_dependencies_before_execution(self):
        op, exchange_manager = _operator_with_exchange_manager()
        tm = _trading_mode_mock()
        tm.symbol = "BTC/USDT"
        strategy_result = {
            "eval_note": 1.0,
            "symbol": "BTC/USDT",
            "time_frame": "1h",
            "evaluator_name": "SimpleStrategyEvaluator",
            "evaluator_type": evaluators_enums.EvaluatorMatrixTypes.STRATEGIES.value,
            "cryptocurrency": "BTC",
        }
        with mock.patch.object(
            dsl_interpreter.PreComputingCallOperator,
            "pre_compute",
            mock.AsyncMock(),
        ):
            with mock.patch.object(
                op,
                "get_computed_value_by_parameter",
                return_value={},
            ):
                with mock.patch.object(
                    op,
                    "get_last_execution_result",
                    return_value={"prior": True},
                ):
                    with mock.patch.object(
                        op,
                        "get_dynamic_dependencies",
                        return_value=[mock.Mock(result=strategy_result)],
                    ):
                        with mock.patch(
                            "octobot_trading.modes.mode_dsl_factory.evaluator_api.seed_matrix_from_evaluator_result",
                        ) as seed_mock:
                            with mock.patch.object(
                                op,
                                "_create_trading_modes",
                                mock.AsyncMock(return_value=[tm]),
                            ):
                                await op.pre_compute()
        seed_mock.assert_called_once_with(
            _TEST_MATRIX_ID,
            exchange_manager.exchange_name,
            evaluator_result.EvaluatorResult.from_dict(strategy_result),
        )
        tm.manual_trigger.assert_awaited_once_with(
            {
                "trigger_source": common_enums.TriggerSource.MANUAL.value,
                "kwargs": {
                    "matrix_id": _TEST_MATRIX_ID,
                    "cryptocurrency": "BTC",
                },
            },
        )

    async def test_sets_value_and_invokes_manual_trigger_for_each_mode(self):
        op, em = _operator_with_exchange_manager()
        tm_a = _trading_mode_mock(waiting_time=10.0, dsl_state={"id": "a"}, name="A")
        tm_b = _trading_mode_mock(waiting_time=20.0, dsl_state={"id": "b"}, name="B")
        with mock.patch.object(
            dsl_interpreter.PreComputingCallOperator,
            "pre_compute",
            mock.AsyncMock(),
        ):
            with mock.patch.object(
                op,
                "get_computed_value_by_parameter",
                return_value={"qty": 1},
            ):
                with mock.patch.object(
                    op,
                    "get_last_execution_result",
                    return_value={"prior": True},
                ):
                    with mock.patch.object(
                        op,
                        "_optimize_initial_portfolio",
                        mock.AsyncMock(),
                    ) as optimize_mock:
                        with mock.patch.object(
                            op,
                            "_create_trading_modes",
                            mock.AsyncMock(return_value=[tm_a, tm_b]),
                        ) as create_mock:
                            await op.pre_compute()
        optimize_mock.assert_not_awaited()
        create_mock.assert_awaited_once_with(
            FakeTradingModeBeta,
            {"qty": 1},
            em,
            None,
        )
        tm_a.manual_trigger.assert_awaited_once_with(
            {
                "trigger_source": common_enums.TriggerSource.MANUAL.value,
                "kwargs": {"matrix_id": _TEST_MATRIX_ID},
            },
        )
        tm_b.manual_trigger.assert_awaited_once_with(
            {
                "trigger_source": common_enums.TriggerSource.MANUAL.value,
                "kwargs": {"matrix_id": _TEST_MATRIX_ID},
            },
        )
        assert op.value is not dsl_interpreter.UNINITIALIZED_VALUE
        inner = op.value[dsl_interpreter.ReCallingOperatorResult.__name__][
            "last_execution_result"
        ]
        assert inner[dsl_interpreter.ReCallingOperatorResultKeys.WAITING_TIME.value] == 10.0
        # Summary stores merged per-mode `get_dsl_state()` as a JSON string under "state".
        merged_dsl = json.loads(inner[trading_mode_dsl_factory.STATE_KEY])
        assert merged_dsl["id"] == "b"

    async def test_calls_optimize_initial_portfolio_on_first_execution(self):
        op, em = _operator_with_exchange_manager()
        tm = _trading_mode_mock()
        with mock.patch.object(
            dsl_interpreter.PreComputingCallOperator,
            "pre_compute",
            mock.AsyncMock(),
        ):
            with mock.patch.object(
                op,
                "get_computed_value_by_parameter",
                return_value={
                    trading_mode_dsl_factory.ENABLE_INITIAL_PORTFOLIO_OPTIMIZATION: True,
                },
            ):
                with mock.patch.object(
                    op,
                    "_create_trading_modes",
                    mock.AsyncMock(return_value=[tm]),
                ):
                    with mock.patch.object(
                        op,
                        "_optimize_initial_portfolio",
                        mock.AsyncMock(),
                    ) as optimize_mock:
                        await op.pre_compute()
        optimize_mock.assert_awaited_once_with([tm], [], {})

    async def test_skips_optimize_when_enable_initial_portfolio_optimization_false(self):
        op, _em = _operator_with_exchange_manager()
        tm = _trading_mode_mock()
        with mock.patch.object(
            dsl_interpreter.PreComputingCallOperator,
            "pre_compute",
            mock.AsyncMock(),
        ):
            with mock.patch.object(
                op,
                "get_computed_value_by_parameter",
                return_value={trading_mode_dsl_factory.ENABLE_INITIAL_PORTFOLIO_OPTIMIZATION: False},
            ):
                with mock.patch.object(
                    op,
                    "_create_trading_modes",
                    mock.AsyncMock(return_value=[tm]),
                ):
                    with mock.patch.object(
                        op,
                        "_optimize_initial_portfolio",
                        mock.AsyncMock(),
                    ) as optimize_mock:
                        await op.pre_compute()
        optimize_mock.assert_not_awaited()
        tm.manual_trigger.assert_awaited_once()

    async def test_skips_optimize_when_get_last_execution_result_truthy(self):
        op, em = _operator_with_exchange_manager()
        tm = _trading_mode_mock()
        with mock.patch.object(
            dsl_interpreter.PreComputingCallOperator,
            "pre_compute",
            mock.AsyncMock(),
        ):
            with mock.patch.object(
                op,
                "get_computed_value_by_parameter",
                return_value={},
            ):
                with mock.patch.object(
                    op,
                    "get_last_execution_result",
                    return_value={"waiting_time": 5.0},
                ):
                    with mock.patch.object(
                        op,
                        "_create_trading_modes",
                        mock.AsyncMock(return_value=[tm]),
                    ):
                        with mock.patch.object(
                            op,
                            "_optimize_initial_portfolio",
                            mock.AsyncMock(),
                        ) as optimize_mock:
                            await op.pre_compute()
        optimize_mock.assert_not_awaited()

    async def test_optimize_failure_is_logged_and_execution_continues(self):
        op, em = _operator_with_exchange_manager()
        tm = _trading_mode_mock()
        logger = mock.Mock()
        with mock.patch.object(
            dsl_interpreter.PreComputingCallOperator,
            "pre_compute",
            mock.AsyncMock(),
        ):
            with mock.patch.object(
                op,
                "get_computed_value_by_parameter",
                return_value={
                    trading_mode_dsl_factory.ENABLE_INITIAL_PORTFOLIO_OPTIMIZATION: True,
                },
            ):
                with mock.patch.object(
                    op,
                    "_create_trading_modes",
                    mock.AsyncMock(return_value=[tm]),
                ):
                    with mock.patch.object(
                        op,
                        "_optimize_initial_portfolio",
                        mock.AsyncMock(side_effect=RuntimeError("optimize failed")),
                    ):
                        with mock.patch.object(
                            op,
                            "_get_logger",
                            return_value=logger,
                        ):
                            await op.pre_compute()
        logger.exception.assert_called_once()
        tm.manual_trigger.assert_awaited_once()
        assert op.value is not dsl_interpreter.UNINITIALIZED_VALUE


class TestExecuteTradingModeWaitingInterval:
    @staticmethod
    def _param_with_last_execution(waiting_time: float, last_execution_time: float) -> dict:
        inner = _last_execution_result_dict(
            waiting_time=waiting_time,
            last_execution_time=last_execution_time,
        )
        return {
            dsl_interpreter.ReCallableOperatorMixin.LAST_EXECUTION_RESULT_KEY: {
                dsl_interpreter.ReCallingOperatorResult.__name__: {
                    "last_execution_result": inner,
                },
            },
        }

    async def test_skips_manual_trigger_and_logs_when_honor_and_remaining_positive(self):
        # Honor interval: remaining wait positive — no manual_trigger, skip log emitted
        op, exchange_manager = _operator_with_exchange_manager()
        trading_mode = _trading_mode_mock(waiting_time=604800.0, name="DCATradingMode")
        trading_mode.symbol = "BTC/USDT"
        trading_mode.should_honor_dsl_waiting_interval_on_recall = mock.Mock(return_value=True)
        fixed_now = 1_700_000_000.0
        last_execution_time = fixed_now - 600.0
        full_waiting_time = 604800.0
        expected_remaining = full_waiting_time - (fixed_now - last_execution_time)
        logger = mock.Mock()
        param_by_name = self._param_with_last_execution(full_waiting_time, last_execution_time)
        with (
            mock.patch("octobot_trading.modes.mode_dsl_factory.time.time", return_value=fixed_now),
            mock.patch.object(op, "_get_logger", return_value=logger),
        ):
            result = await op._execute_trading_mode(trading_mode, _TEST_MATRIX_ID, param_by_name)
        trading_mode.manual_trigger.assert_not_awaited()
        assert result.last_execution_result[
            dsl_interpreter.ReCallingOperatorResultKeys.WAITING_TIME.value
        ] == pytest.approx(expected_remaining)
        logger.info.assert_called_once_with(
            _SKIP_LOG_FORMAT,
            "DCATradingMode",
            exchange_manager.exchange_name,
            "BTC/USDT",
            expected_remaining,
            datetime.datetime.fromtimestamp(
                fixed_now + expected_remaining,
                tz=datetime.timezone.utc,
            ).isoformat(),
        )

    async def test_skips_and_logs_when_symbol_is_none(self):
        op, exchange_manager = _operator_with_exchange_manager()
        trading_mode = _trading_mode_mock(waiting_time=604800.0, name="DCATradingMode")
        trading_mode.symbol = None
        trading_mode.should_honor_dsl_waiting_interval_on_recall = mock.Mock(return_value=True)
        fixed_now = 1_700_000_000.0
        last_execution_time = fixed_now - 600.0
        full_waiting_time = 604800.0
        expected_remaining = full_waiting_time - (fixed_now - last_execution_time)
        logger = mock.Mock()
        param_by_name = self._param_with_last_execution(full_waiting_time, last_execution_time)
        with (
            mock.patch("octobot_trading.modes.mode_dsl_factory.time.time", return_value=fixed_now),
            mock.patch.object(op, "_get_logger", return_value=logger),
        ):
            await op._execute_trading_mode(trading_mode, _TEST_MATRIX_ID, param_by_name)
        trading_mode.manual_trigger.assert_not_awaited()
        logger.info.assert_called_once_with(
            _SKIP_LOG_FORMAT,
            "DCATradingMode",
            exchange_manager.exchange_name,
            None,
            expected_remaining,
            datetime.datetime.fromtimestamp(
                fixed_now + expected_remaining,
                tz=datetime.timezone.utc,
            ).isoformat(),
        )

    async def test_triggers_when_honor_but_interval_elapsed(self):
        # Honor interval: elapsed — manual_trigger runs normally
        op, _exchange_manager = _operator_with_exchange_manager()
        trading_mode = _trading_mode_mock(waiting_time=120.0)
        trading_mode.should_honor_dsl_waiting_interval_on_recall = mock.Mock(return_value=True)
        fixed_now = 2_000_000.0
        param_by_name = self._param_with_last_execution(100.0, fixed_now - 500.0)
        with mock.patch("octobot_trading.modes.mode_dsl_factory.time.time", return_value=fixed_now):
            await op._execute_trading_mode(trading_mode, _TEST_MATRIX_ID, param_by_name)
        trading_mode.manual_trigger.assert_awaited_once()

    async def test_triggers_when_honor_false_even_with_remaining(self):
        # Default modes (e.g. grid): no wait gate even when recall payload has remaining time
        op, _exchange_manager = _operator_with_exchange_manager()
        trading_mode = _trading_mode_mock()
        fixed_now = 1_500_000.0
        param_by_name = self._param_with_last_execution(3600.0, fixed_now - 10.0)
        with mock.patch("octobot_trading.modes.mode_dsl_factory.time.time", return_value=fixed_now):
            await op._execute_trading_mode(trading_mode, _TEST_MATRIX_ID, param_by_name)
        trading_mode.manual_trigger.assert_awaited_once()

    async def test_triggers_when_last_result_incomplete(self):
        # Missing last_execution_time in recall — cannot skip, manual_trigger runs
        op, _exchange_manager = _operator_with_exchange_manager()
        trading_mode = _trading_mode_mock()
        trading_mode.should_honor_dsl_waiting_interval_on_recall = mock.Mock(return_value=True)
        with mock.patch.object(
            op,
            "get_last_execution_result",
            return_value={"waiting_time": 3600.0},
        ):
            await op._execute_trading_mode(trading_mode, _TEST_MATRIX_ID, {})
        trading_mode.manual_trigger.assert_awaited_once()


class TestOptimizeInitialPortfolio:
    async def test_returns_early_when_mode_does_not_support_optimization(self):
        op, _em = _operator_with_exchange_manager()
        tm = _trading_mode_mock(supports_portfolio_optimization=False)
        logger = mock.Mock()
        with mock.patch.object(op, "_get_logger", return_value=logger):
            await op._optimize_initial_portfolio([tm], [], {})
        logger.info.assert_called_once()
        assert "does not support initial" in logger.info.call_args[0][0]
        tm.optimize_initial_portfolio.assert_not_called()

    async def test_calls_optimize_when_mode_supports_it(self):
        op, em = _operator_with_exchange_manager()
        tm = _trading_mode_mock(supports_portfolio_optimization=True)
        tm.optimize_initial_portfolio = mock.AsyncMock()
        portfolio_holder = mock.Mock()
        em.exchange_personal_data.portfolio_manager.portfolio.portfolio = portfolio_holder
        with mock.patch(
            "octobot_trading.modes.mode_dsl_factory.personal_data.portfolio_to_float",
            return_value={},
        ):
            with mock.patch(
                "octobot_trading.modes.mode_dsl_factory.personal_data.get_balance_summary",
                return_value="summary",
            ):
                with mock.patch.object(op, "_get_logger", return_value=mock.Mock()):
                    await op._optimize_initial_portfolio(
                        [tm],
                        mock.sentinel.sellable,
                        mock.sentinel.tickers,
                    )
        tm.optimize_initial_portfolio.assert_awaited_once_with(
            mock.sentinel.sellable,
            mock.sentinel.tickers,
        )
