#  Drakkar-Software OctoBot-Flow
#  Copyright (c) Drakkar-Software, All rights reserved.
import copy

import mock
import octobot_commons.dsl_interpreter as dsl_interpreter_module
import octobot_commons.profiles as commons_profiles_module

import octobot_flow.entities as octobot_flow_entities
import octobot_flow.entities.actions.action_details as action_details_module
import octobot_flow.entities.actions.actions_dag as actions_dag_module
import octobot_flow.enums as flow_enums_module
import octobot_flow.logic.actions.actions_executor as actions_executor_module


def _apply_configuration_init(action_id: str) -> action_details_module.ConfiguredActionDetails:
    return action_details_module.ConfiguredActionDetails(
        id=action_id,
        action=flow_enums_module.ActionType.APPLY_CONFIGURATION.value,
    )


def _dsl_head_action(
    action_id: str,
    dsl_script: str,
    init_action_id: str,
) -> action_details_module.DSLScriptActionDetails:
    return action_details_module.DSLScriptActionDetails(
        id=action_id,
        dsl_script=dsl_script,
        dependencies=[
            action_details_module.ActionDependency(action_id=init_action_id),
        ],
    )


def _recalling_result_dict(
    keyword: str,
    *,
    reset_to_id: str | None = None,
    waiting_time: float = 7200.0,
    last_execution_time: float = 1_700_000_000.0,
) -> dict:
    return {
        dsl_interpreter_module.ReCallingOperatorResult.__name__: dsl_interpreter_module.ReCallingOperatorResult(
            keyword=keyword,
            reset_to_id=reset_to_id,
            last_execution_result={
                dsl_interpreter_module.ReCallingOperatorResultKeys.WAITING_TIME.value: waiting_time,
                dsl_interpreter_module.ReCallingOperatorResultKeys.LAST_EXECUTION_TIME.value: (
                    last_execution_time
                ),
            },
        ).to_dict(include_default_values=False)
    }


def _executor_for_dag(dag: actions_dag_module.ActionsDAG) -> actions_executor_module.ActionsExecutor:
    automation = octobot_flow_entities.AutomationDetails(
        metadata=octobot_flow_entities.AutomationMetadata(automation_id="aid"),
        actions_dag=dag,
    )
    return actions_executor_module.ActionsExecutor(
        None,
        None,
        commons_profiles_module.ProfileData(),
        automation,
        dag.actions,
        False,
    )


class TestResetDagToAttachesRecallOnExecutableDslHeads:
    def test_attaches_recalling_previous_result_to_parallel_dsl_heads(self):
        init_action = _apply_configuration_init("action_init")
        init_action.complete(result={"done": True})
        head_a_action = _dsl_head_action("action_head_a", "fake_operator_a()", "action_init")
        head_a_action.complete(result=[{"value": 1}])
        head_b_action = _dsl_head_action("action_head_b", "fake_operator_b()", "action_init")
        head_b_action.complete(result=[{"value": 2}])
        merge_action = action_details_module.DSLScriptActionDetails(
            id="action_merge",
            dsl_script="merge_operators()",
            dependencies=[
                action_details_module.ActionDependency(action_id="action_head_a"),
                action_details_module.ActionDependency(action_id="action_head_b"),
            ],
        )
        merge_action.complete(result=[{"value": 3}])
        dag = actions_dag_module.ActionsDAG(
            actions=[
                init_action,
                head_a_action,
                head_b_action,
                merge_action,
            ],
        )
        executor = _executor_for_dag(dag)
        recall = dsl_interpreter_module.ReCallingOperatorResult(
            keyword="d_c_a_trading_mode",
            reset_to_id="action_init",
            last_execution_result={
                dsl_interpreter_module.ReCallingOperatorResultKeys.WAITING_TIME.value: 7200.0,
                dsl_interpreter_module.ReCallingOperatorResultKeys.LAST_EXECUTION_TIME.value: 1_700_000_000.0,
            },
        )
        executor._reset_dag_to(recall)
        executable_dsl_ids = {
            action.id
            for action in dag.get_executable_actions()
            if isinstance(action, action_details_module.DSLScriptActionDetails)
        }
        assert executable_dsl_ids == {"action_head_a", "action_head_b"}
        for action in dag.get_executable_actions():
            if not isinstance(action, action_details_module.DSLScriptActionDetails):
                continue
            assert dsl_interpreter_module.ReCallingOperatorResult.is_re_calling_operator_result(
                action.previous_execution_result
            )
            wrapper = dsl_interpreter_module.ReCallingOperatorResult.from_dict(
                action.previous_execution_result[
                    dsl_interpreter_module.ReCallingOperatorResult.__name__
                ]
            )
            assert wrapper.reset_to_id == "action_init"
            assert wrapper.last_execution_result["waiting_time"] == 7200.0
            assert wrapper.keyword == dsl_interpreter_module.get_dsl_statement_operator_name(
                str(action.dsl_script)
            )


class TestResetDagToPreservesSameActionRecallingPrevious:
    def test_preserves_operator_recalling_previous_after_same_action_reset(self):
        init_action = _apply_configuration_init("action_init")
        init_action.complete(result={"done": True})
        loop_action = _dsl_head_action("action_loop", "d_c_a_trading_mode()", "action_init")
        operator_result = _recalling_result_dict(
            "d_c_a_trading_mode",
            reset_to_id=None,
            waiting_time=60.0,
        )
        loop_action.complete(result=operator_result)
        dag = actions_dag_module.ActionsDAG(actions=[init_action, loop_action])
        executor = _executor_for_dag(dag)
        recall = dsl_interpreter_module.ReCallingOperatorResult(
            keyword="d_c_a_trading_mode",
            reset_to_id="action_loop",
            last_execution_result={
                dsl_interpreter_module.ReCallingOperatorResultKeys.WAITING_TIME.value: 60.0,
                dsl_interpreter_module.ReCallingOperatorResultKeys.LAST_EXECUTION_TIME.value: 1_700_000_000.0,
            },
        )
        executor._reset_dag_to(recall)
        preserved_previous = copy.deepcopy(loop_action.previous_execution_result)
        wrapper = dsl_interpreter_module.ReCallingOperatorResult.from_dict(
            loop_action.previous_execution_result[
                dsl_interpreter_module.ReCallingOperatorResult.__name__
            ]
        )
        assert wrapper.reset_to_id is None
        assert loop_action.previous_execution_result == preserved_previous


class TestResetDagToSameActionComplexScript:
    def test_does_not_parse_complex_dsl_when_previous_is_already_recalling(self):
        init_action = _apply_configuration_init("action_init")
        init_action.complete(result={"done": True})
        complex_script = "wait(50, 100, return_remaining_time=True) if now_ms() < 2000000 else None"
        wait_action = action_details_module.DSLScriptActionDetails(
            id="action_wait",
            dsl_script=complex_script,
            dependencies=[
                action_details_module.ActionDependency(action_id="action_init"),
            ],
        )
        wait_action.complete(
            result=_recalling_result_dict("wait", reset_to_id=None, waiting_time=50.0),
        )
        dag = actions_dag_module.ActionsDAG(actions=[init_action, wait_action])
        executor = _executor_for_dag(dag)
        recall = dsl_interpreter_module.ReCallingOperatorResult(
            keyword="wait",
            reset_to_id="action_wait",
            last_execution_result={
                dsl_interpreter_module.ReCallingOperatorResultKeys.WAITING_TIME.value: 50.0,
                dsl_interpreter_module.ReCallingOperatorResultKeys.LAST_EXECUTION_TIME.value: 1_700_000_000.0,
            },
        )
        with mock.patch.object(
            dsl_interpreter_module,
            "get_dsl_statement_operator_name",
            side_effect=AssertionError("must not parse complex dsl on same-action path"),
        ):
            executor._reset_dag_to(recall)


class TestResetDagToReAttachesAfterResetWipesPrevious:
    def test_reinherits_when_reset_cleared_previous_to_none(self):
        init_action = _apply_configuration_init("action_init")
        init_action.complete(result={"done": True})
        head_action = _dsl_head_action("action_head", "fake_operator_a()", "action_init")
        head_action.complete(result=[{"value": 1}])
        head_action.previous_execution_result = _recalling_result_dict(
            "fake_operator_a",
            reset_to_id="action_init",
            waiting_time=100.0,
        )
        head_action.result = None
        dag = actions_dag_module.ActionsDAG(actions=[init_action, head_action])
        executor = _executor_for_dag(dag)
        recall = dsl_interpreter_module.ReCallingOperatorResult(
            keyword="tail_operator",
            reset_to_id="action_init",
            last_execution_result={
                dsl_interpreter_module.ReCallingOperatorResultKeys.WAITING_TIME.value: 7200.0,
                dsl_interpreter_module.ReCallingOperatorResultKeys.LAST_EXECUTION_TIME.value: 1_700_000_000.0,
            },
        )
        executor._reset_dag_to(recall)
        wrapper = dsl_interpreter_module.ReCallingOperatorResult.from_dict(
            head_action.previous_execution_result[
                dsl_interpreter_module.ReCallingOperatorResult.__name__
            ]
        )
        assert wrapper.last_execution_result["waiting_time"] == 7200.0
        assert wrapper.keyword == "fake_operator_a"