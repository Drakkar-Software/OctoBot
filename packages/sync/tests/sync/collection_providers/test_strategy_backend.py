#  Drakkar-Software OctoBot-Sync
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

import mock
import pytest

import octobot.community.authentication as community_authentication
import octobot_sync.sync.collection_backend.errors as collection_errors
import octobot_sync.sync.collection_providers.strategy_keys as strategy_keys
import octobot_sync.crypto as sync_crypto
import octobot_sync.sync.collection_backend.base_local_collection_storage as base_storage_module
import octobot_sync.sync.collection_providers.user_strategy_provider as strategy_provider_module
import octobot_sync.constants as sync_constants
import octobot_protocol.models as protocol_models
import octobot_sync.enums as sync_enums


_TEST_ADDRESS = "0xaaabbbcccddd"
_TEST_PRIVATE_KEY = "private-key"


def _patch_wallet(private_key: str = _TEST_PRIVATE_KEY):
    wallet = mock.Mock()
    wallet.private_key = private_key
    auth = mock.Mock()
    auth.get_wallet_by_user_id.return_value = wallet
    return mock.patch.object(
        community_authentication.CommunityAuthentication,
        "instance",
        return_value=auth,
    )


def _legacy_grid_strategy_state_json() -> str:
    return json.dumps(
        {
            "version": sync_constants.USER_STRATEGIES_STATE_VERSION,
            "strategies": [
                {
                    "id": "strat-legacy",
                    "version": "1",
                    "reference_market": "USDC",
                    "configuration": {
                        "configuration_type": "grid",
                        "pair_settings": None,
                        "name": None,
                        "config": None,
                    },
                }
            ],
        }
    )


def _persist_encrypted_legacy_strategy_state(
    tmp_path,
    address: str,
    private_key: str,
) -> None:
    collection = sync_enums.TemporaryCollections.TEMP_USER_STRATEGIES.value
    blob = sync_crypto.encrypt_bytes_to_blob_dict(
        _legacy_grid_strategy_state_json().encode("utf-8"),
        private_key,
        collection,
    )
    path = tmp_path / collection / f"{address}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(blob, handle)


class TestStrategyProviderCollection:
    def test_collection_is_user_strategies(self):
        assert strategy_provider_module.StrategyProvider.COLLECTION == sync_enums.TemporaryCollections.TEMP_USER_STRATEGIES.value

    def test_storage_collection_matches(self, tmp_path):
        provider = strategy_provider_module.StrategyProvider(base_folder=str(tmp_path))
        assert provider._storage.collection == sync_enums.TemporaryCollections.TEMP_USER_STRATEGIES.value

    def test_storage_is_base_local_collection_storage(self, tmp_path):
        provider = strategy_provider_module.StrategyProvider(base_folder=str(tmp_path))
        assert isinstance(provider._storage, base_storage_module.BaseLocalCollectionStorage)


class TestStrategyProviderStateFormat:
    def test_state_version_matches_user_strategies_constant(self):
        assert strategy_provider_module.StrategyProvider.STATE_VERSION == sync_constants.USER_STRATEGIES_STATE_VERSION

    def test_state_class_is_strategies_state(self):
        assert strategy_provider_module.StrategyProvider.STATE_CLASS is protocol_models.StrategiesState

    def test_items_key_is_strategies(self):
        assert strategy_provider_module.StrategyProvider.ITEMS_KEY == "strategies"


class TestStrategyProviderGetItemId:
    def test_returns_composite_strategy_key(self, tmp_path):
        provider = strategy_provider_module.StrategyProvider(base_folder=str(tmp_path))
        strategy = mock.Mock()
        strategy.id = "strat-42"
        strategy.version = "2.0.0"
        assert provider._get_item_id(strategy) == "strat-42@2.0.0"


def _minimal_strategy(
    *,
    strategy_id: str,
    version: str,
    name: str = "Test strategy",
) -> protocol_models.Strategy:
    configuration = protocol_models.GenericProcessConfiguration(
        configuration_type=protocol_models.ActionConfigurationType.GENERIC_PROCESS,
        profile_data={"profile_details": {"id": strategy_id}},
    )
    sample_timestamp = datetime.datetime(2026, 1, 15, tzinfo=datetime.UTC)
    return protocol_models.Strategy(
        id=strategy_id,
        version=version,
        name=name,
        reference_market="USDT",
        created_at=sample_timestamp,
        updated_at=sample_timestamp,
        configuration=protocol_models.StrategyConfiguration(configuration),
    )


class TestStrategyProviderCompositeCrud:
    def test_create_two_versions_same_id(self, tmp_path):
        provider = strategy_provider_module.StrategyProvider(base_folder=str(tmp_path))
        first = _minimal_strategy(strategy_id="strat-1", version="1.0.0")
        second = _minimal_strategy(strategy_id="strat-1", version="2.0.0", name="v2")
        with _patch_wallet():
            provider.create_item(_TEST_ADDRESS, first)
            provider.create_item(_TEST_ADDRESS, second)
            listed = provider.list_items(_TEST_ADDRESS)
        assert len(listed) == 2
        assert {strategy_keys.strategy_item_key_from_strategy(item) for item in listed} == {
            "strat-1@1.0.0",
            "strat-1@2.0.0",
        }

    def test_duplicate_exact_composite_key_raises(self, tmp_path):
        provider = strategy_provider_module.StrategyProvider(base_folder=str(tmp_path))
        strategy = _minimal_strategy(strategy_id="strat-1", version="1.0.0")
        with _patch_wallet():
            provider.create_item(_TEST_ADDRESS, strategy)
            with pytest.raises(collection_errors.DuplicateItemError):
                provider.create_item(_TEST_ADDRESS, strategy)

    def test_get_and_delete_by_composite_key(self, tmp_path):
        provider = strategy_provider_module.StrategyProvider(base_folder=str(tmp_path))
        first = _minimal_strategy(strategy_id="strat-1", version="1.0.0")
        second = _minimal_strategy(strategy_id="strat-1", version="2.0.0")
        with _patch_wallet():
            provider.create_item(_TEST_ADDRESS, first)
            provider.create_item(_TEST_ADDRESS, second)
            assert provider.get_item(_TEST_ADDRESS, "strat-1@1.0.0").version == "1.0.0"
            provider.delete_item(_TEST_ADDRESS, "strat-1@1.0.0")
            remaining = provider.list_items(_TEST_ADDRESS)
        assert len(remaining) == 1
        assert remaining[0].version == "2.0.0"

    def test_update_same_version_and_rename_version(self, tmp_path):
        provider = strategy_provider_module.StrategyProvider(base_folder=str(tmp_path))
        original = _minimal_strategy(strategy_id="strat-1", version="1.0.0", name="original")
        with _patch_wallet():
            provider.create_item(_TEST_ADDRESS, original)
            renamed = _minimal_strategy(strategy_id="strat-1", version="2.0.0", name="renamed")
            provider.update_item(_TEST_ADDRESS, renamed, lookup_version="1.0.0")
            listed = provider.list_items(_TEST_ADDRESS)
            assert len(listed) == 1
            assert listed[0].version == "2.0.0"
            assert listed[0].name == "renamed"
            in_place = _minimal_strategy(strategy_id="strat-1", version="2.0.0", name="mutated")
            provider.update_item(_TEST_ADDRESS, in_place)
            fetched = provider.get_item(_TEST_ADDRESS, "strat-1@2.0.0")
        assert fetched.name == "mutated"

    def test_rename_onto_existing_key_raises_duplicate(self, tmp_path):
        provider = strategy_provider_module.StrategyProvider(base_folder=str(tmp_path))
        first = _minimal_strategy(strategy_id="strat-1", version="1.0.0")
        second = _minimal_strategy(strategy_id="strat-1", version="2.0.0")
        with _patch_wallet():
            provider.create_item(_TEST_ADDRESS, first)
            provider.create_item(_TEST_ADDRESS, second)
            rename_collision = _minimal_strategy(strategy_id="strat-1", version="2.0.0", name="collision")
            with pytest.raises(collection_errors.DuplicateItemError):
                provider.update_item(_TEST_ADDRESS, rename_collision, lookup_version="1.0.0")

    def test_get_strategy_by_reference_hits_and_errors(self, tmp_path):
        provider = strategy_provider_module.StrategyProvider(base_folder=str(tmp_path))
        strategy = _minimal_strategy(strategy_id="strat-1", version="1.0.0")
        with _patch_wallet():
            provider.create_item(_TEST_ADDRESS, strategy)
            fetched = provider.get_strategy_by_reference(_TEST_ADDRESS, "strat-1", "1.0.0")
            assert fetched.version == "1.0.0"
            with pytest.raises(collection_errors.ItemVersionNotFoundError):
                provider.get_strategy_by_reference(_TEST_ADDRESS, "strat-1", "9.9.9")
            with pytest.raises(collection_errors.ItemNotFoundError):
                provider.get_strategy_by_reference(_TEST_ADDRESS, "missing", "1.0.0")


class TestStrategyProviderListItems:
    def test_list_items_loads_legacy_grid_configuration(self, tmp_path):
        _persist_encrypted_legacy_strategy_state(
            tmp_path,
            _TEST_ADDRESS,
            _TEST_PRIVATE_KEY,
        )
        provider = strategy_provider_module.StrategyProvider(base_folder=str(tmp_path))
        with _patch_wallet():
            strategies = provider.list_items(_TEST_ADDRESS)

        assert len(strategies) == 1
        assert strategies[0].id == "strat-legacy"
        assert strategies[0].reference_market == "USDC"
        assert strategies[0].configuration.actual_instance is None
