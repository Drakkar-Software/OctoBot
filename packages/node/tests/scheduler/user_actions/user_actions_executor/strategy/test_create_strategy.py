#  Drakkar-Software OctoBot-Node
#  Copyright (c) 2025 Drakkar-Software, All rights reserved.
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

import mock
import pytest

from . import strategy_executor_test_utils
from .. import provider_assertions

import octobot.community.authentication as community_authentication_module
import octobot_sync.server as sync_server_module
import octobot_sync.sync
import octobot_sync.sync.collection_backend.errors as collection_errors
import octobot_protocol.models as protocol_models

import octobot_node.errors as node_errors
import octobot_node.scheduler.user_actions.user_actions_executor.strategy.create_strategy as create_strategy_executor

from tests.functional_tests.util import authenticator_mocks as authenticator_mocks_module

_REAL_PROVIDER_PRIVATE_KEY = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"
_REAL_PROVIDER_PASSPHRASE = "strategyReplay1!"


class TestCreateStrategyActionExecutorExecute:
    @pytest.mark.asyncio
    async def test_calls_provider_create_with_wallet_and_strategy(self):
        strategy_model = strategy_executor_test_utils.minimal_strategy(strategy_id="new-strategy")
        inner = protocol_models.CreateStrategyConfiguration(
            action_type=protocol_models.UserActionType.STRATEGY_CREATE,
            configuration=strategy_model,
        )
        user_action = protocol_models.UserAction(
            id="ua-create-strategy",
            configuration=strategy_executor_test_utils.wrap_configuration(inner),
        )
        provider_mock = mock.Mock()
        with (
            mock.patch(
                "octobot_sync.sync.collection_providers.StrategyProvider.instance",
                return_value=provider_mock,
            ),
            mock.patch(
                "octobot_node.scheduler.user_actions.user_actions_executor.strategy.create_strategy.node_journal.record_strategy_create_succeeded",
            ) as record_strategy_create_succeeded_mock,
        ):
            executor = create_strategy_executor.CreateStrategyActionExecutor(
                strategy_executor_test_utils.WALLET_ADDRESS,
            )
            await executor.execute(user_action)
        record_strategy_create_succeeded_mock.assert_called_once_with(
            strategy_id="new-strategy",
            strategy=strategy_model,
            user_action_id="ua-create-strategy",
        )
        provider_mock.create_item.assert_called_once_with(
            strategy_executor_test_utils.WALLET_ADDRESS,
            strategy_model,
        )
        provider_assertions.assert_user_action_terminal_state(
            user_action=user_action,
            expected_status=protocol_models.UserActionStatus.COMPLETED,
            result_channel="strategy",
            expect_error_details=False,
        )

    @pytest.mark.asyncio
    async def test_raises_when_configuration_missing(self):
        user_action = protocol_models.UserAction(id="ua-bad", configuration=None)
        executor = create_strategy_executor.CreateStrategyActionExecutor(
            strategy_executor_test_utils.WALLET_ADDRESS,
        )
        with pytest.raises(node_errors.InvalidUserActionPayloadError, match="create-strategy configuration"):
            await executor.execute(user_action)
        provider_assertions.assert_user_action_terminal_state(
            user_action=user_action,
            expected_status=protocol_models.UserActionStatus.FAILED,
            result_channel="strategy",
            expect_error_details=True,
            expected_error_message=protocol_models.StrategyActionResultErrorMessage.INVALID_CONFIGURATION,
        )

    @pytest.mark.asyncio
    async def test_raises_when_payload_type_wrong(self):
        inner = protocol_models.DeleteStrategyConfiguration(
            action_type=protocol_models.UserActionType.STRATEGY_DELETE,
            id="x",
            version="1.0.0",
        )
        user_action = protocol_models.UserAction(
            id="ua-wrong",
            configuration=strategy_executor_test_utils.wrap_configuration(inner),
        )
        executor = create_strategy_executor.CreateStrategyActionExecutor(
            strategy_executor_test_utils.WALLET_ADDRESS,
        )
        with pytest.raises(node_errors.InvalidUserActionPayloadError, match="CreateStrategyConfiguration"):
            await executor.execute(user_action)
        provider_assertions.assert_user_action_terminal_state(
            user_action=user_action,
            expected_status=protocol_models.UserActionStatus.FAILED,
            result_channel="strategy",
            expect_error_details=True,
            expected_error_message=protocol_models.StrategyActionResultErrorMessage.INVALID_CONFIGURATION,
        )

    @pytest.mark.asyncio
    async def test_duplicate_strategy_error_propagates(self):
        strategy_model = strategy_executor_test_utils.minimal_strategy(strategy_id="dup-strategy")
        # Not a replay: the registered strategy has the same id@version but different content.
        stored_strategy = strategy_executor_test_utils.minimal_strategy(
            strategy_id="dup-strategy",
            profile_data={"profile_details": {"id": "other-profile"}},
        )
        inner = protocol_models.CreateStrategyConfiguration(
            action_type=protocol_models.UserActionType.STRATEGY_CREATE,
            configuration=strategy_model,
        )
        user_action = protocol_models.UserAction(
            id="ua-dup",
            configuration=strategy_executor_test_utils.wrap_configuration(inner),
        )
        provider_mock = mock.Mock()
        provider_mock.create_item.side_effect = collection_errors.DuplicateItemError("dup-strategy")
        provider_mock.get_strategy_by_reference.return_value = stored_strategy
        with mock.patch(
            "octobot_sync.sync.collection_providers.StrategyProvider.instance",
            return_value=provider_mock,
        ):
            executor = create_strategy_executor.CreateStrategyActionExecutor(
                strategy_executor_test_utils.WALLET_ADDRESS,
            )
            with pytest.raises(collection_errors.DuplicateItemError):
                await executor.execute(user_action)
        provider_mock.get_strategy_by_reference.assert_called_once_with(
            strategy_executor_test_utils.WALLET_ADDRESS,
            "dup-strategy",
            "1.0.0",
        )
        provider_assertions.assert_user_action_terminal_state(
            user_action=user_action,
            expected_status=protocol_models.UserActionStatus.FAILED,
            result_channel="strategy",
            expect_error_details=True,
            expected_error_message=protocol_models.StrategyActionResultErrorMessage.DUPLICATE_ITEM,
        )

    @pytest.mark.asyncio
    async def test_reuses_registered_strategy_on_identical_duplicate(self):
        strategy_model = strategy_executor_test_utils.minimal_strategy(strategy_id="replayed-strategy")
        # Separately built to prove value equality, not object identity.
        stored_strategy = strategy_executor_test_utils.minimal_strategy(strategy_id="replayed-strategy")
        inner = protocol_models.CreateStrategyConfiguration(
            action_type=protocol_models.UserActionType.STRATEGY_CREATE,
            configuration=strategy_model,
        )
        user_action = protocol_models.UserAction(
            id="ua-replay",
            configuration=strategy_executor_test_utils.wrap_configuration(inner),
        )
        provider_mock = mock.Mock()
        provider_mock.create_item.side_effect = collection_errors.DuplicateItemError("replayed-strategy")
        provider_mock.get_strategy_by_reference.return_value = stored_strategy
        with (
            mock.patch(
                "octobot_sync.sync.collection_providers.StrategyProvider.instance",
                return_value=provider_mock,
            ),
            mock.patch(
                "octobot_node.scheduler.user_actions.user_actions_executor.strategy.create_strategy.node_journal.record_strategy_create_succeeded",
            ) as record_strategy_create_succeeded_mock,
        ):
            executor = create_strategy_executor.CreateStrategyActionExecutor(
                strategy_executor_test_utils.WALLET_ADDRESS,
            )
            await executor.execute(user_action)
        provider_mock.create_item.assert_called_once_with(
            strategy_executor_test_utils.WALLET_ADDRESS,
            strategy_model,
        )
        provider_mock.get_strategy_by_reference.assert_called_once_with(
            strategy_executor_test_utils.WALLET_ADDRESS,
            "replayed-strategy",
            "1.0.0",
        )
        record_strategy_create_succeeded_mock.assert_called_once_with(
            strategy_id="replayed-strategy",
            strategy=stored_strategy,
            user_action_id="ua-replay",
        )
        provider_assertions.assert_user_action_terminal_state(
            user_action=user_action,
            expected_status=protocol_models.UserActionStatus.COMPLETED,
            result_channel="strategy",
            expect_error_details=False,
        )

    @pytest.mark.asyncio
    async def test_duplicate_error_propagates_on_configuration_mismatch(self):
        strategy_model = strategy_executor_test_utils.minimal_strategy(strategy_id="conflict-strategy")
        stored_strategy = strategy_executor_test_utils.minimal_strategy(
            strategy_id="conflict-strategy",
            profile_data={"profile_details": {"id": "other-profile"}},
        )
        inner = protocol_models.CreateStrategyConfiguration(
            action_type=protocol_models.UserActionType.STRATEGY_CREATE,
            configuration=strategy_model,
        )
        user_action = protocol_models.UserAction(
            id="ua-conflict",
            configuration=strategy_executor_test_utils.wrap_configuration(inner),
        )
        provider_mock = mock.Mock()
        provider_mock.create_item.side_effect = collection_errors.DuplicateItemError("conflict-strategy")
        provider_mock.get_strategy_by_reference.return_value = stored_strategy
        with mock.patch(
            "octobot_sync.sync.collection_providers.StrategyProvider.instance",
            return_value=provider_mock,
        ):
            executor = create_strategy_executor.CreateStrategyActionExecutor(
                strategy_executor_test_utils.WALLET_ADDRESS,
            )
            with pytest.raises(collection_errors.DuplicateItemError):
                await executor.execute(user_action)
        provider_mock.get_strategy_by_reference.assert_called_once_with(
            strategy_executor_test_utils.WALLET_ADDRESS,
            "conflict-strategy",
            "1.0.0",
        )
        provider_assertions.assert_user_action_terminal_state(
            user_action=user_action,
            expected_status=protocol_models.UserActionStatus.FAILED,
            result_channel="strategy",
            expect_error_details=True,
            expected_error_message=protocol_models.StrategyActionResultErrorMessage.DUPLICATE_ITEM,
        )

    @pytest.mark.asyncio
    async def test_duplicate_error_propagates_when_registered_strategy_vanished(self):
        strategy_model = strategy_executor_test_utils.minimal_strategy(strategy_id="gone-strategy")
        inner = protocol_models.CreateStrategyConfiguration(
            action_type=protocol_models.UserActionType.STRATEGY_CREATE,
            configuration=strategy_model,
        )
        user_action = protocol_models.UserAction(
            id="ua-gone",
            configuration=strategy_executor_test_utils.wrap_configuration(inner),
        )
        provider_mock = mock.Mock()
        provider_mock.create_item.side_effect = collection_errors.DuplicateItemError("gone-strategy")
        provider_mock.get_strategy_by_reference.side_effect = collection_errors.ItemVersionNotFoundError("gone-strategy")
        with mock.patch(
            "octobot_sync.sync.collection_providers.StrategyProvider.instance",
            return_value=provider_mock,
        ):
            executor = create_strategy_executor.CreateStrategyActionExecutor(
                strategy_executor_test_utils.WALLET_ADDRESS,
            )
            with pytest.raises(collection_errors.DuplicateItemError):
                await executor.execute(user_action)
        provider_mock.get_strategy_by_reference.assert_called_once_with(
            strategy_executor_test_utils.WALLET_ADDRESS,
            "gone-strategy",
            "1.0.0",
        )
        # The vanished conflicting item must not surface as strategy_not_found.
        provider_assertions.assert_user_action_terminal_state(
            user_action=user_action,
            expected_status=protocol_models.UserActionStatus.FAILED,
            result_channel="strategy",
            expect_error_details=True,
            expected_error_message=protocol_models.StrategyActionResultErrorMessage.DUPLICATE_ITEM,
        )


class TestCreateStrategyReplayWithRealProvider:
    """Non-mocked: a real filesystem-backed StrategyProvider keyed by id@version."""

    @pytest.mark.asyncio
    async def test_identical_replay_reuses_stored_and_conflicting_create_fails(self, tmp_path):
        provider = octobot_sync.sync.StrategyProvider(base_folder=str(tmp_path))
        # The provider resolves the wallet from user_id, so import a real local wallet.
        wallet = sync_server_module.derive_user_id(_REAL_PROVIDER_PRIVATE_KEY)
        authentication_instance = authenticator_mocks_module.build_community_authentication(
            _REAL_PROVIDER_PRIVATE_KEY,
            _REAL_PROVIDER_PASSPHRASE,
        )

        def _action(action_id, strategy):
            inner = protocol_models.CreateStrategyConfiguration(
                action_type=protocol_models.UserActionType.STRATEGY_CREATE,
                configuration=strategy,
            )
            return protocol_models.UserAction(
                id=action_id,
                configuration=strategy_executor_test_utils.wrap_configuration(inner),
            )

        def _executor():
            return create_strategy_executor.CreateStrategyActionExecutor(wallet)

        with (
            mock.patch.object(
                community_authentication_module.CommunityAuthentication,
                "instance",
                return_value=authentication_instance,
            ),
            mock.patch(
                "octobot_sync.sync.collection_providers.StrategyProvider.instance",
                return_value=provider,
            ),
            mock.patch(
                "octobot_node.scheduler.user_actions.user_actions_executor.strategy.create_strategy.node_journal.record_strategy_create_succeeded",
            ) as record_strategy_create_succeeded_mock,
        ):
            # 1. First create of s@1.0.0 succeeds and is persisted.
            first = _action("ua-real-first", strategy_executor_test_utils.minimal_strategy(strategy_id="s"))
            await _executor().execute(first)
            assert len(provider.list_items(wallet)) == 1
            stored = provider.get_strategy_by_reference(wallet, "s", "1.0.0")

            # 2. Identical replay (same id@version, same content) completes and reuses the stored strategy.
            replay = _action("ua-real-replay", strategy_executor_test_utils.minimal_strategy(strategy_id="s"))
            await _executor().execute(replay)
            assert len(provider.list_items(wallet)) == 1
            record_strategy_create_succeeded_mock.assert_called_with(
                strategy_id="s",
                strategy=stored,
                user_action_id="ua-real-replay",
            )
            provider_assertions.assert_user_action_terminal_state(
                user_action=replay,
                expected_status=protocol_models.UserActionStatus.COMPLETED,
                result_channel="strategy",
                expect_error_details=False,
            )

            # 3. Different content for the same s@1.0.0 is a conflict: duplicate_item.
            conflict = _action(
                "ua-real-conflict",
                strategy_executor_test_utils.minimal_strategy(strategy_id="s", name="Other name"),
            )
            with pytest.raises(collection_errors.DuplicateItemError):
                await _executor().execute(conflict)
            provider_assertions.assert_user_action_terminal_state(
                user_action=conflict,
                expected_status=protocol_models.UserActionStatus.FAILED,
                result_channel="strategy",
                expect_error_details=True,
                expected_error_message=protocol_models.StrategyActionResultErrorMessage.DUPLICATE_ITEM,
            )
            assert provider.get_strategy_by_reference(wallet, "s", "1.0.0") == stored


class TestIsIdenticalStrategy:
    def test_returns_true_for_identical_strategies(self):
        stored_strategy = strategy_executor_test_utils.minimal_strategy(strategy_id="s")
        replay_strategy = strategy_executor_test_utils.minimal_strategy(strategy_id="s")
        assert create_strategy_executor._is_identical_strategy(stored_strategy, replay_strategy) is True

    def test_returns_true_when_replay_carries_explicit_null_optionals(self):
        base_kwargs = {
            "id": "s",
            "version": "1.0.0",
            "reference_market": "USDT",
            "configuration": protocol_models.StrategyConfiguration(
                protocol_models.GenericProcessConfiguration(
                    configuration_type=protocol_models.ActionConfigurationType.GENERIC_PROCESS,
                    profile_data={"profile_details": {"id": "s"}},
                )
            ),
        }
        stored_strategy = protocol_models.Strategy(**base_kwargs)
        replay_strategy = protocol_models.Strategy(
            name=None,
            description=None,
            created_at=None,
            updated_at=None,
            **base_kwargs,
        )
        assert create_strategy_executor._is_identical_strategy(stored_strategy, replay_strategy) is True

    def test_returns_false_on_version_mismatch(self):
        stored_strategy = strategy_executor_test_utils.minimal_strategy(strategy_id="s")
        replay_strategy = strategy_executor_test_utils.minimal_strategy(strategy_id="s", version="2.0.0")
        assert create_strategy_executor._is_identical_strategy(stored_strategy, replay_strategy) is False

    def test_returns_false_on_configuration_mismatch(self):
        stored_strategy = strategy_executor_test_utils.minimal_strategy(strategy_id="s")
        replay_strategy = strategy_executor_test_utils.minimal_strategy(
            strategy_id="s",
            profile_data={"profile_details": {"id": "other"}},
        )
        assert create_strategy_executor._is_identical_strategy(stored_strategy, replay_strategy) is False
