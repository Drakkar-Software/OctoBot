import dataclasses
import decimal
import json
import typing

import octobot_commons.dataclasses as commons_dataclasses
import octobot_commons.errors as commons_errors
import octobot_copy.constants as copy_constants
import octobot_copy.enums as copy_enums


@dataclasses.dataclass
class AccountCopySettings(commons_dataclasses.MinimizableDataclass):
    synchronization_policy: copy_enums.SynchronizationPolicy = (
        copy_enums.SynchronizationPolicy.SELL_REMOVED_INDEX_COINS_AS_SOON_AS_POSSIBLE
    )
    # Minimum ratio of the portfolio that must be rebalanced to trigger a rebalance
    rebalance_trigger_min_ratio: decimal.Decimal = decimal.Decimal("0.05") # 5%
    # Minimum ratio of quote(ref market) in portfolio to trigger a rebalance
    quote_asset_rebalance_ratio_threshold: decimal.Decimal = decimal.Decimal("0.1") # 10%
    # Percentage of the portfolio to trade (distributed among targeted coins).
    reference_market_ratio: decimal.Decimal = decimal.Decimal("1") # 100%
     # When True, coins in portfolio that are not in targeted coins will be sold to free up funds for the rebalance.
    sell_untargeted_traded_coins: bool = True
    # Min order size safety factor: ideal amount must be at least this multiple of the exchange min cost
    min_order_size_margin: decimal.Decimal = decimal.Decimal("2")
    # Allow skipping assets that don't meet minimum order size requirements instead of aborting portfolio rebalancing
    allow_skip_asset: bool = False
    # When True, planner holdings ratios include value tied up in open orders
    can_include_assets_in_open_orders_in_holdings_ratio: bool = False
    # When True, holdings ratios may use available balances when traded assets are locked in portfolio
    use_available_holdings_in_holdings_ratio: bool = False
    mirrored_order_quantity_ratio_threshold: decimal.Decimal = copy_constants.DEFAULT_MIRRORED_ORDER_QUANTITY_RATIO_THRESHOLD
    mirrored_order_price_ratio_threshold: decimal.Decimal = copy_constants.DEFAULT_MIRRORED_ORDER_PRICE_RATIO_THRESHOLD
    # Defer cancelling mirrored copier orders when reference open orders disappeared (wall time.time)
    mirrored_orphan_cancel_grace_seconds: float = float(copy_constants.FILL_ORDER_TIMEOUT)
    mirrored_orphan_grace_abort_threshold: int = copy_constants.DEFAULT_MIRRORED_ORPHAN_ORDERS_GRACE_ABORT_THRESHOLD
    missed_signals_grace_abort_threshold: int = copy_constants.DEFAULT_MISSED_SIGNALS_GRACE_ABORT_THRESHOLD
    mirrored_orphan_grace_pair_ratio_max_delta: decimal.Decimal = (
        copy_constants.DEFAULT_MIRRORED_ORPHAN_GRACE_PAIR_RATIO_MAX_DELTA
    )

    def __post_init__(self):
        if self.synchronization_policy:
            self.synchronization_policy = copy_enums.SynchronizationPolicy(self.synchronization_policy)
        if self.rebalance_trigger_min_ratio:
            self.rebalance_trigger_min_ratio = decimal.Decimal(str(self.rebalance_trigger_min_ratio))
        if self.quote_asset_rebalance_ratio_threshold:
            self.quote_asset_rebalance_ratio_threshold = decimal.Decimal(str(self.quote_asset_rebalance_ratio_threshold))
        if self.reference_market_ratio:
            self.reference_market_ratio = decimal.Decimal(str(self.reference_market_ratio))
        if self.min_order_size_margin:
            self.min_order_size_margin = decimal.Decimal(str(self.min_order_size_margin))
        if self.mirrored_orphan_grace_pair_ratio_max_delta:
            self.mirrored_orphan_grace_pair_ratio_max_delta = decimal.Decimal(
                str(self.mirrored_orphan_grace_pair_ratio_max_delta)
            )


def parse_account_copy_settings(raw: typing.Any) -> "AccountCopySettings":
    """
    Parse ``account_copy_settings`` from a DSL parameter (JSON string, dict, or None for defaults).
    """
    if raw is None:
        return AccountCopySettings()
    if isinstance(raw, dict):
        return AccountCopySettings.from_dict(raw)
    if not isinstance(raw, str):
        raise commons_errors.InvalidParameterFormatError(
            f"account_copy_settings must be a JSON string, got {type(raw).__name__}"
        )
    try:
        return AccountCopySettings.from_dict(json.loads(raw))
    except json.JSONDecodeError as err:
        raise commons_errors.InvalidParameterFormatError(
            f"Invalid account_copy_settings JSON: {err}"
        ) from err
