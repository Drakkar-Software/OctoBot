#  This file is part of OctoBot Node (https://github.com/Drakkar-Software/OctoBot-Node)
#  Copyright (c) 2025 Drakkar-Software, All rights reserved.
#
#  OctoBot Node is free software; you can redistribute it and/or
#  modify it under the terms of the GNU General Public License as published by
#  the Free Software Foundation; either version 3.0 of the License, or (at
#  your option) any later version.
#
#  OctoBot is distributed in the hope that it will be useful,
#  but WITHOUT ANY WARRANTY; without even the implied warranty of
#  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
#  General Public License for more details.
#
#  You should have received a copy of the GNU General Public License along
#  with OctoBot. If not, see <https://www.gnu.org/licenses/>.

import typing

import octobot_sync.sync.collection_backend.errors as collection_errors
import octobot_sync.sync.collection_providers as collection_providers
import octobot_protocol.models as protocol_models

import octobot_node.errors as node_errors
import octobot_node.scheduler.user_actions.user_actions_executor.strategy.strategy_user_action_executor as strategy_user_action_executor
import octobot_node.scheduler.user_actions.user_actions_executor.strategy.strategy_profile_validation as strategy_profile_validation

import octobot.community.node_journal as node_journal


def _get_create_strategy_payload(
    user_action: protocol_models.UserAction,
) -> protocol_models.CreateStrategyConfiguration:
    wrapper = user_action.configuration
    if wrapper is None or wrapper.actual_instance is None:
        raise node_errors.InvalidUserActionPayloadError(
            "UserAction.configuration must wrap a concrete create-strategy configuration."
        )
    payload = wrapper.actual_instance
    if not isinstance(payload, protocol_models.CreateStrategyConfiguration):
        raise node_errors.InvalidUserActionPayloadError(
            "CreateStrategyActionExecutor expected CreateStrategyConfiguration, "
            f"got {type(payload).__name__}"
        )
    return payload


def _is_identical_strategy(
    stored_strategy: protocol_models.Strategy,
    strategy: protocol_models.Strategy,
) -> bool:
    """True when ``strategy`` is a replay of the already stored ``stored_strategy``.

    Compares the canonical ``to_dict()`` forms: protocol models dump with
    ``exclude_none=True`` and the configuration oneOf wrapper delegates to its
    actual instance, matching the strategy provider's load-time sanitizer
    None-dropping. A re-parsed identical payload therefore compares equal to
    its stored counterpart regardless of explicit null fields.
    """
    return stored_strategy.to_dict() == strategy.to_dict()


class CreateStrategyActionExecutor(
    strategy_user_action_executor.StrategyUserActionExecutor,
):
    async def _do_execute(
        self,
        user_action: protocol_models.UserAction,
    ) -> None:
        create_payload = _get_create_strategy_payload(user_action)
        strategy_profile_validation.validate_profile_strategy_configuration(
            create_payload.configuration
        )
        stored_strategy = self._create_or_reuse_strategy(create_payload.configuration)
        self._mark_user_action_completed(user_action)
        node_journal.record_strategy_create_succeeded(
            strategy_id=create_payload.configuration.id,
            strategy=stored_strategy,
            user_action_id=user_action.id,
        )

    def _create_or_reuse_strategy(
        self,
        strategy: protocol_models.Strategy,
    ) -> protocol_models.Strategy:
        """Register ``strategy``, reusing the already stored item when this
        ``strategy_create`` replays an identical registered strategy (user
        action retry, re-executed shared proposal, outbox redelivery).

        Re-raises the provider's ``DuplicateItemError`` when the stored item
        with the same id@version holds different content: a conflicting create keeps
        failing as ``duplicate_item`` (``strategy_edit`` is the replace-by-id
        path), including when the conflicting item vanishes before it can be
        compared.
        """
        strategy_provider = collection_providers.StrategyProvider.instance()
        try:
            strategy_provider.create_item(self._user_id, strategy)
            return strategy
        except collection_errors.DuplicateItemError as duplicate_error:
            stored_strategy = self._get_stored_strategy(strategy.id, strategy.version)
            if stored_strategy is None or not _is_identical_strategy(stored_strategy, strategy):
                raise duplicate_error
            return stored_strategy

    def _get_stored_strategy(
        self,
        strategy_id: str,
        version: str,
    ) -> typing.Optional[protocol_models.Strategy]:
        try:
            return collection_providers.StrategyProvider.instance().get_strategy_by_reference(
                self._user_id,
                strategy_id,
                version,
            )
        except collection_errors.ItemNotFoundError:
            return None
