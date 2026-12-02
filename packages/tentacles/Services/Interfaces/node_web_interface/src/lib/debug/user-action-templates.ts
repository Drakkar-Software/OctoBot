import type {
  Account,
  AccountAuthentication,
  AccountReference,
  AccountSpecifics,
  AutomationConfiguration,
  AutomationSignalType,
  CopyConfiguration,
  CreateAccountAuthConfiguration,
  CreateAccountConfiguration,
  CreateAutomationConfiguration,
  CreateExchangeConfigConfiguration,
  CreateStrategyConfiguration,
  DeleteAccountAuthConfiguration,
  DeleteAccountConfiguration,
  DeleteExchangeConfigConfiguration,
  DeleteStrategyConfiguration,
  DetailedAssetsForTradingType,
  EditAccountAuthConfiguration,
  EditAccountConfiguration,
  EditAutomationConfiguration,
  EditExchangeConfigConfiguration,
  EditStrategyConfiguration,
  EvaluatorConfiguration,
  ExchangeAccount,
  ExchangeConfig,
  GenericProcessConfiguration,
  MarketMakingConfiguration,
  MarketMakingSymbolConfiguration,
  RefreshAccountsConfiguration,
  ResetAccountTradingDataConfiguration,
  RestartAutomationConfiguration,
  SignalAutomationConfiguration,
  SignalBotConfiguration,
  StopAutomationConfiguration,
  Strategy,
  StrategyConfiguration,
  StrategyEvaluatorConfiguration,
  StrategyReference,
  TradingTentaclesConfiguration,
  UpdateHistoricalExchangesDataConfiguration,
  UserAction,
  UserActionConfiguration,
  UserActionType,
} from "@/client"
import { defaultSignalActionsPayloadText } from "@/lib/debug/signal-payload"

export { buildDefaultDslActionsSignalPayload } from "@/lib/debug/signal-payload"

export const DEFAULT_USER_ACTION_TYPE: UserActionType = "automation_stop"

export const TEMPLATE_STRATEGY_ID = "STRATEGY_ID"
export const TEMPLATE_STRATEGY_VERSION = "1.0.0"
export const TEMPLATE_MASTER_STRATEGY_ID = "MASTER_STRATEGY_ID"
export const TEMPLATE_ACCOUNT_ID = "ACCOUNT_ID"
export const TEMPLATE_ACCOUNT_AUTH_ID = "ACCOUNT_AUTH_ID"
export const TEMPLATE_EXCHANGE_CONFIG_ID = "EXCHANGE_CONFIG_ID"
export const TEMPLATE_AUTOMATION_ID = "AUTOMATION_ID"

export type UserActionTemplateKey =
  | UserActionType
  | "strategy_create_grid"
  | "strategy_create_index"
  | "strategy_create_copy"
  | "strategy_create_dca"
  | "strategy_create_dca_always_long"
  | "strategy_create_dca_time_based"
  | "strategy_create_market_making"
  | "strategy_create_generic_process"
  | "strategy_create_signal_bot"

export const DEFAULT_USER_ACTION_TEMPLATE_KEY: UserActionTemplateKey =
  DEFAULT_USER_ACTION_TYPE

export const USER_ACTION_TEMPLATE_OPTIONS: {
  value: UserActionTemplateKey
  label: string
}[] = [
  { value: "automation_create", label: "Automation create" },
  { value: "automation_edit", label: "Automation edit" },
  { value: "automation_stop", label: "Automation stop" },
  { value: "automation_restart", label: "Automation restart" },
  { value: "automation_signal", label: "Automation signal" },
  { value: "account_create", label: "Account create" },
  { value: "account_edit", label: "Account edit" },
  { value: "account_delete", label: "Account delete" },
  { value: "account_auth_create", label: "Account auth create" },
  { value: "account_auth_edit", label: "Account auth edit" },
  { value: "account_auth_delete", label: "Account auth delete" },
  { value: "accounts_refresh", label: "Accounts refresh" },
  { value: "update_historical_exchanges_data", label: "Update historical exchanges data" },
  { value: "reset_account_trading_data", label: "Reset account trading data" },
  { value: "exchange_config_create", label: "Exchange config create" },
  { value: "exchange_config_edit", label: "Exchange config edit" },
  { value: "exchange_config_delete", label: "Exchange config delete" },
  { value: "strategy_create", label: "Strategy create" },
  { value: "strategy_create_grid", label: "Strategy create (grid)" },
  { value: "strategy_create_index", label: "Strategy create (index)" },
  { value: "strategy_create_copy", label: "Strategy create (copy trading)" },
  {
    value: "strategy_create_dca",
    label: "Strategy create (DCA, 2 evaluators)",
  },
  {
    value: "strategy_create_dca_always_long",
    label: "Strategy create (DCA, always trigger long)",
  },
  {
    value: "strategy_create_dca_time_based",
    label: "Strategy create (DCA, time based daily)",
  },
  {
    value: "strategy_create_market_making",
    label: "Strategy create (market making)",
  },
  {
    value: "strategy_create_generic_process",
    label: "Strategy create (generic process OctoBot)",
  },
  {
    value: "strategy_create_signal_bot",
    label: "Strategy create (signal bot)",
  },
  { value: "strategy_edit", label: "Strategy edit" },
  { value: "strategy_delete", label: "Strategy delete" },
]

export const DEFAULT_TRADING_SIGNAL_PAYLOAD = `{
  "strategy_id": "test-strategy-id",
  "account": {
    "version": "1.0.0",
    "updated_at": 0,
    "copied_assets": []
  }
}`

type DebugUserActionConfiguration =
  | CreateAutomationConfiguration
  | EditAutomationConfiguration
  | StopAutomationConfiguration
  | RestartAutomationConfiguration
  | SignalAutomationConfiguration
  | CreateStrategyConfiguration
  | EditStrategyConfiguration
  | DeleteStrategyConfiguration
  | CreateAccountConfiguration
  | EditAccountConfiguration
  | DeleteAccountConfiguration
  | CreateAccountAuthConfiguration
  | EditAccountAuthConfiguration
  | DeleteAccountAuthConfiguration
  | RefreshAccountsConfiguration
  | UpdateHistoricalExchangesDataConfiguration
  | ResetAccountTradingDataConfiguration
  | CreateExchangeConfigConfiguration
  | EditExchangeConfigConfiguration
  | DeleteExchangeConfigConfiguration

type StrategyConfigurationVariant =
  | TradingTentaclesConfiguration
  | CopyConfiguration
  | GenericProcessConfiguration
  | MarketMakingConfiguration
  | SignalBotConfiguration

function assertNever(value: never): never {
  throw new Error(`Unexpected value: ${String(value)}`)
}

/** OpenAPI oneOf bridge: runtime JSON uses flat strategy configuration objects. */
function asStrategyConfiguration(
  configuration: StrategyConfigurationVariant,
): StrategyConfiguration {
  return configuration as StrategyConfiguration
}

/** OpenAPI oneOf bridge: runtime JSON uses flat exchange account specifics. */
function asAccountSpecifics(specifics: ExchangeAccount): AccountSpecifics {
  return specifics as AccountSpecifics
}

/** OpenAPI oneOf bridge: runtime JSON uses flat user-action configuration payloads. */
function userAction(
  id: string,
  configuration: DebugUserActionConfiguration,
): UserAction {
  return {
    id,
    configuration: configuration as UserActionConfiguration,
  }
}

function userActionJson(userActionPayload: UserAction): string {
  return JSON.stringify(userActionPayload, null, 2)
}

export function defaultSignalPayloadText(
  signalType: AutomationSignalType,
): string {
  switch (signalType) {
    case "actions":
      return defaultSignalActionsPayloadText("dsl_json")
    case "trading_signal":
      return DEFAULT_TRADING_SIGNAL_PAYLOAD
    default:
      return ""
  }
}

function currentIsoTimestamp(): string {
  return new Date().toISOString()
}

function newResourceId(): string {
  return crypto.randomUUID()
}

function uniqueUserActionId(prefix: string): string {
  return `${prefix}-${newResourceId()}`
}

function sampleStrategyReference(
  id = TEMPLATE_STRATEGY_ID,
  emitSignals = false,
): StrategyReference {
  return {
    id,
    version: TEMPLATE_STRATEGY_VERSION,
    emit_signals: emitSignals,
  } satisfies StrategyReference
}

function sampleAutomationConfiguration(): AutomationConfiguration {
  return {
    name: "Automation",
    created_at: currentIsoTimestamp(),
    updated_at: null,
    strategy: sampleStrategyReference(),
    accounts: [{ id: TEMPLATE_ACCOUNT_ID } satisfies AccountReference],
  } satisfies AutomationConfiguration
}

function sampleAutomationCreateConfiguration(): AutomationConfiguration {
  return {
    ...sampleAutomationConfiguration(),
    id: newResourceId(),
  } satisfies AutomationConfiguration
}

function sampleExchangeAccountSpecifics(): ExchangeAccount {
  return {
    account_type: "exchange",
    remote_account_id: "",
    exchange_config_ids: [TEMPLATE_EXCHANGE_CONFIG_ID],
  } satisfies ExchangeAccount
}

function sampleAccountConfiguration(
  id = TEMPLATE_ACCOUNT_ID,
  authId: string | null = null,
): Account {
  return {
    id,
    name: "My account",
    is_simulated: true,
    created_at: currentIsoTimestamp(),
    authentication_id: authId,
    specifics: asAccountSpecifics(sampleExchangeAccountSpecifics()),
  } satisfies Account
}

function sampleDefaultAccountAssets(): Array<DetailedAssetsForTradingType> {
  return [
    {
      trading_type: "spot",
      assets: [
        {
          symbol: "USDC",
          total: 1000,
          available: 1000,
        },
      ],
    },
  ]
}

function sampleAccountCreateConfiguration(
  id = TEMPLATE_ACCOUNT_ID,
  authId: string | null = null,
): Account {
  return {
    ...sampleAccountConfiguration(id, authId),
    assets: sampleDefaultAccountAssets(),
  } satisfies Account
}

function sampleAccountAuthConfiguration(
  id = TEMPLATE_ACCOUNT_AUTH_ID,
): AccountAuthentication {
  return {
    id,
    api_key: null,
    api_secret: null,
    api_passphrase: null,
    public_key: null,
    private_key: null,
    seed_phrase: null,
  } satisfies AccountAuthentication
}

function sampleExchangeConfig(id = TEMPLATE_EXCHANGE_CONFIG_ID): ExchangeConfig {
  return {
    id,
    name: "binance-main",
    exchange: "binance",
    sandboxed: false,
    historical_trade_symbols: ["BTC/USDT", "ETH/USDT"],
  } satisfies ExchangeConfig
}

function sampleStrategyShell(
  id: string,
  name: string,
  configuration: StrategyConfigurationVariant,
  referenceMarket = "USDC",
): Strategy {
  return {
    id,
    version: TEMPLATE_STRATEGY_VERSION,
    name,
    reference_market: referenceMarket,
    created_at: currentIsoTimestamp(),
    updated_at: currentIsoTimestamp(),
    configuration: asStrategyConfiguration(configuration),
  } satisfies Strategy
}

function sampleTradingTentaclesStrategyShell(
  id: string,
  name: string,
  tradingConfiguration: TradingTentaclesConfiguration,
  referenceMarket = "USDC",
): Strategy {
  return sampleStrategyShell(id, name, tradingConfiguration, referenceMarket)
}

function sampleGenericProcessStrategyConfiguration(
  id = TEMPLATE_STRATEGY_ID,
): Strategy {
  return sampleStrategyShell(id, "My strategy", {
    configuration_type: "generic_process",
    profile_data: {},
  } satisfies GenericProcessConfiguration)
}

function sampleGenericProcessOctobotStrategyConfiguration(
  id = TEMPLATE_STRATEGY_ID,
): Strategy {
  return sampleStrategyShell(
    id,
    "Generic process OctoBot strategy",
    {
      configuration_type: "generic_process",
    } satisfies GenericProcessConfiguration,
    "USDC",
  )
}

function sampleSignalBotStrategyConfiguration(
  id = TEMPLATE_STRATEGY_ID,
): Strategy {
  return sampleStrategyShell(
    id,
    "Signal bot strategy",
    {
      configuration_type: "signal_bot",
      sync_interval_with_open_trades_seconds: 3600,
      sync_interval_without_open_trades_seconds: 14400,
    } satisfies SignalBotConfiguration,
    "USDC",
  )
}

function sampleGridPairSettings(
  symbol: string,
  flatSpread: number,
  flatIncrement: number,
  buyCount: number,
  sellCount: number,
  enableTrailingUp: boolean,
  enableTrailingDown: boolean,
  orderByOrderTrailing: boolean,
): Record<string, unknown> {
  return {
    pair: symbol,
    flat_spread: flatSpread,
    flat_increment: flatIncrement,
    buy_orders_count: buyCount,
    sell_orders_count: sellCount,
    sell_funds: 0,
    buy_funds: 0,
    starting_price: 0,
    buy_volume_per_order: 0,
    sell_volume_per_order: 0,
    ignore_exchange_fees: true,
    reinvest_profits: true,
    mirror_order_delay: 0,
    use_existing_orders_only: false,
    allow_funds_redispatch: false,
    enable_trailing_up: enableTrailingUp,
    enable_trailing_down: enableTrailingDown,
    order_by_order_trailing: orderByOrderTrailing,
    funds_redispatch_interval: 24,
  }
}

function sampleGridStrategyConfiguration(id = TEMPLATE_STRATEGY_ID): Strategy {
  return sampleTradingTentaclesStrategyShell(id, "My grid strategy", {
    configuration_type: "trading_tentacles",
    name: "GridTradingMode",
    config: {
      pair_settings: [
        sampleGridPairSettings(
          "BTC/USDC",
          3000,
          1000,
          4,
          4,
          false,
          false,
          false,
        ),
      ],
    },
  } satisfies TradingTentaclesConfiguration)
}

function sampleIndexStrategyConfiguration(id = TEMPLATE_STRATEGY_ID): Strategy {
  return sampleTradingTentaclesStrategyShell(id, "My index strategy", {
    configuration_type: "trading_tentacles",
    name: "IndexTradingMode",
    config: {
      index_content: [{ name: "BTC", value: 1.0 }],
      rebalance_trigger_min_percent: 5.0,
    },
  } satisfies TradingTentaclesConfiguration)
}

function sampleCopyStrategyConfiguration(id = TEMPLATE_STRATEGY_ID): Strategy {
  return sampleStrategyShell(id, "My copy trading strategy", {
    configuration_type: "copy",
    strategy_id: TEMPLATE_MASTER_STRATEGY_ID,
  } satisfies CopyConfiguration)
}

const DCA_TRADED_SYMBOLS = ["BTC/USDC", "ETH/USDC"] as const

function sampleDcaStrategyConfiguration(id = TEMPLATE_STRATEGY_ID): Strategy {
  return sampleTradingTentaclesStrategyShell(
    id,
    "My DCA strategy (2 evaluators)",
    {
      configuration_type: "trading_tentacles",
      name: "DCATradingMode",
      config: {
        buy_order_amount: "8%t",
        exit_limit_orders_price_percent: 1.75,
        entry_limit_orders_price_percent: 1.5,
        secondary_entry_orders_count: 1,
        secondary_entry_orders_amount: "7%t",
        secondary_entry_orders_price_percent: 1.0,
        use_stop_losses: false,
        stop_loss_price_percent: 10,
        trigger_mode: "Maximum evaluators signals based",
        use_init_entry_orders: false,
        trading_pairs: [],
        time_frames: ["1h"],
      },
      strategies: [
        {
          name: "SimpleStrategyEvaluator",
          config: {},
          time_frames: ["1h"],
        } satisfies StrategyEvaluatorConfiguration,
      ],
      evaluators: [
        {
          name: "RSIMomentumEvaluator",
          config: {
            period_length: 12,
            long_threshold: 50,
            short_threshold: 70,
          },
          symbols: [...DCA_TRADED_SYMBOLS],
          include_in_construction_candle: false,
        } satisfies EvaluatorConfiguration,
        {
          name: "EMAMomentumEvaluator",
          config: {
            period_length: 10,
            price_threshold_percent: 1.0,
            reverse_signal: false,
          },
          symbols: [...DCA_TRADED_SYMBOLS],
          include_in_construction_candle: false,
        } satisfies EvaluatorConfiguration,
      ],
    } satisfies TradingTentaclesConfiguration,
    "USDC",
  )
}

function sampleDcaAlwaysLongStrategyConfiguration(
  id = TEMPLATE_STRATEGY_ID,
): Strategy {
  return sampleTradingTentaclesStrategyShell(
    id,
    "My DCA strategy (always trigger long)",
    {
      configuration_type: "trading_tentacles",
      name: "DCATradingMode",
      config: {
        buy_order_amount: "8%t",
        exit_limit_orders_price_percent: 1.75,
        entry_limit_orders_price_percent: 1.5,
        secondary_entry_orders_count: 1,
        secondary_entry_orders_amount: "7%t",
        secondary_entry_orders_price_percent: 1.0,
        use_stop_losses: false,
        stop_loss_price_percent: 10,
        trigger_mode: "Always trigger long",
        use_init_entry_orders: true,
        trading_pairs: [...DCA_TRADED_SYMBOLS],
        time_frames: ["1h"],
      },
    } satisfies TradingTentaclesConfiguration,
    "USDC",
  )
}

function sampleDcaTimeBasedStrategyConfiguration(
  id = TEMPLATE_STRATEGY_ID,
): Strategy {
  return sampleTradingTentaclesStrategyShell(
    id,
    "My DCA strategy (time based daily)",
    {
      configuration_type: "trading_tentacles",
      name: "DCATradingMode",
      config: {
        buy_order_amount: "8%t",
        exit_limit_orders_price_percent: 1.75,
        entry_limit_orders_price_percent: 1.5,
        secondary_entry_orders_count: 1,
        secondary_entry_orders_amount: "7%t",
        secondary_entry_orders_price_percent: 1.0,
        use_stop_losses: false,
        stop_loss_price_percent: 10,
        trigger_mode: "Time based",
        minutes_before_next_buy: 1440,
        use_init_entry_orders: false,
        trading_pairs: [...DCA_TRADED_SYMBOLS],
        time_frames: [],
      },
    } satisfies TradingTentaclesConfiguration,
    "USDC",
  )
}

function sampleMarketMakingSymbolConfiguration(
  tradingPair: string,
  exchange: string,
): MarketMakingSymbolConfiguration {
  return {
    trading_pair: tradingPair,
    exchange,
    reference_price: [
      {
        exchange,
        pair: tradingPair,
        weight: 1,
        formula: "",
      },
    ],
    min_spread: 5,
    max_spread: 20,
    order_book_depth: {
      cumulated_volume_percent: 6,
      percent_daily_trading_volume: 1,
    },
    bids_count: 5,
    asks_count: 5,
    orders_distribution: "linear",
    funds_distribution: "flat",
    max_base_budget: 0,
    max_quote_budget: 0,
    min_base_budget: 100000,
    min_quote_budget: 1000,
  } satisfies MarketMakingSymbolConfiguration
}

function sampleMarketMakingStrategyConfiguration(
  id = TEMPLATE_STRATEGY_ID,
): Strategy {
  const exchange = "binance"
  const tradingPair = "BTC/USDC"
  return sampleStrategyShell(
    id,
    "My market making strategy",
    {
      configuration_type: "market_making",
      pair_settings: [
        sampleMarketMakingSymbolConfiguration(tradingPair, exchange),
      ],
    } satisfies MarketMakingConfiguration,
    "USDC",
  )
}

export function buildUserActionTemplate(
  templateKey: UserActionTemplateKey,
): UserAction {
  if (templateKey === "strategy_create_grid") {
    return userAction("ua-manual-strategy_create_grid", {
      action_type: "strategy_create",
      configuration: sampleGridStrategyConfiguration(newResourceId()),
    } satisfies CreateStrategyConfiguration)
  }

  if (templateKey === "strategy_create_index") {
    return userAction("ua-manual-strategy_create_index", {
      action_type: "strategy_create",
      configuration: sampleIndexStrategyConfiguration(newResourceId()),
    } satisfies CreateStrategyConfiguration)
  }

  if (templateKey === "strategy_create_copy") {
    return userAction("ua-manual-strategy_create_copy", {
      action_type: "strategy_create",
      configuration: sampleCopyStrategyConfiguration(newResourceId()),
    } satisfies CreateStrategyConfiguration)
  }

  if (templateKey === "strategy_create_dca") {
    return userAction("ua-manual-strategy_create_dca", {
      action_type: "strategy_create",
      configuration: sampleDcaStrategyConfiguration(newResourceId()),
    } satisfies CreateStrategyConfiguration)
  }

  if (templateKey === "strategy_create_dca_always_long") {
    return userAction("ua-manual-strategy_create_dca_always_long", {
      action_type: "strategy_create",
      configuration: sampleDcaAlwaysLongStrategyConfiguration(newResourceId()),
    } satisfies CreateStrategyConfiguration)
  }

  if (templateKey === "strategy_create_dca_time_based") {
    return userAction("ua-manual-strategy_create_dca_time_based", {
      action_type: "strategy_create",
      configuration: sampleDcaTimeBasedStrategyConfiguration(newResourceId()),
    } satisfies CreateStrategyConfiguration)
  }

  if (templateKey === "strategy_create_market_making") {
    return userAction("ua-manual-strategy_create_market_making", {
      action_type: "strategy_create",
      configuration: sampleMarketMakingStrategyConfiguration(newResourceId()),
    } satisfies CreateStrategyConfiguration)
  }

  if (templateKey === "strategy_create_generic_process") {
    return userAction("ua-manual-strategy_create_generic_process", {
      action_type: "strategy_create",
      configuration: sampleGenericProcessOctobotStrategyConfiguration(newResourceId()),
    } satisfies CreateStrategyConfiguration)
  }

  if (templateKey === "strategy_create_signal_bot") {
    return userAction("ua-manual-strategy_create_signal_bot", {
      action_type: "strategy_create",
      configuration: sampleSignalBotStrategyConfiguration(newResourceId()),
    } satisfies CreateStrategyConfiguration)
  }

  const actionType: UserActionType = templateKey
  const id =
    actionType === "automation_stop"
      ? uniqueUserActionId(`ua-manual-${actionType}`)
      : `ua-manual-${actionType}`

  switch (actionType) {
    case "automation_create":
      return userAction(id, {
        action_type: actionType,
        configuration: sampleAutomationCreateConfiguration(),
      } satisfies CreateAutomationConfiguration)
    case "automation_edit":
      return userAction(id, {
        action_type: actionType,
        id: TEMPLATE_AUTOMATION_ID,
        configuration: sampleAutomationConfiguration(),
      } satisfies EditAutomationConfiguration)
    case "automation_stop":
      return userAction(id, {
        action_type: actionType,
        id: TEMPLATE_AUTOMATION_ID,
        cancel_orders: false,
      } satisfies StopAutomationConfiguration)
    case "automation_restart":
      return userAction(id, {
        action_type: actionType,
        id: TEMPLATE_AUTOMATION_ID,
      } satisfies RestartAutomationConfiguration)
    case "automation_signal":
      return userAction(id, {
        action_type: actionType,
        automation_id: TEMPLATE_AUTOMATION_ID,
        signal_type: "forced_trigger",
      } satisfies SignalAutomationConfiguration)
    case "account_create":
      return userAction(id, {
        action_type: actionType,
        configuration: sampleAccountCreateConfiguration(newResourceId()),
      } satisfies CreateAccountConfiguration)
    case "account_edit":
      return userAction(id, {
        action_type: actionType,
        id: TEMPLATE_ACCOUNT_ID,
        configuration: sampleAccountConfiguration(
          TEMPLATE_ACCOUNT_ID,
          TEMPLATE_ACCOUNT_AUTH_ID,
        ),
      } satisfies EditAccountConfiguration)
    case "account_delete":
      return userAction(id, {
        action_type: actionType,
        id: TEMPLATE_ACCOUNT_ID,
      } satisfies DeleteAccountConfiguration)
    case "account_auth_create":
      return userAction(id, {
        action_type: actionType,
        configuration: sampleAccountAuthConfiguration(newResourceId()),
      } satisfies CreateAccountAuthConfiguration)
    case "account_auth_edit":
      return userAction(id, {
        action_type: actionType,
        id: TEMPLATE_ACCOUNT_AUTH_ID,
        configuration: sampleAccountAuthConfiguration(),
      } satisfies EditAccountAuthConfiguration)
    case "account_auth_delete":
      return userAction(id, {
        action_type: actionType,
        id: TEMPLATE_ACCOUNT_AUTH_ID,
      } satisfies DeleteAccountAuthConfiguration)
    case "accounts_refresh":
      return userAction(id, {
        action_type: actionType,
        account_ids: [TEMPLATE_ACCOUNT_ID],
      } satisfies RefreshAccountsConfiguration)
    case "update_historical_exchanges_data":
      return userAction(id, {
        action_type: actionType,
      } satisfies UpdateHistoricalExchangesDataConfiguration)
    case "reset_account_trading_data":
      return userAction(id, {
        action_type: actionType,
        account_ids: [TEMPLATE_ACCOUNT_ID],
      } satisfies ResetAccountTradingDataConfiguration)
    case "exchange_config_create":
      return userAction(id, {
        action_type: actionType,
        configuration: sampleExchangeConfig(newResourceId()),
      } satisfies CreateExchangeConfigConfiguration)
    case "exchange_config_edit":
      return userAction(id, {
        action_type: actionType,
        id: TEMPLATE_EXCHANGE_CONFIG_ID,
        configuration: sampleExchangeConfig(),
      } satisfies EditExchangeConfigConfiguration)
    case "exchange_config_delete":
      return userAction(id, {
        action_type: actionType,
        id: TEMPLATE_EXCHANGE_CONFIG_ID,
      } satisfies DeleteExchangeConfigConfiguration)
    case "strategy_create":
      return userAction(id, {
        action_type: actionType,
        configuration: sampleGenericProcessStrategyConfiguration(
          newResourceId(),
        ),
      } satisfies CreateStrategyConfiguration)
    case "strategy_edit":
      return userAction(id, {
        action_type: actionType,
        id: TEMPLATE_STRATEGY_ID,
        version: TEMPLATE_STRATEGY_VERSION,
        configuration: sampleGenericProcessStrategyConfiguration(),
      } satisfies EditStrategyConfiguration)
    case "strategy_delete":
      return userAction(id, {
        action_type: actionType,
        id: TEMPLATE_STRATEGY_ID,
        version: TEMPLATE_STRATEGY_VERSION,
      } satisfies DeleteStrategyConfiguration)
    default:
      return assertNever(actionType)
  }
}

export function buildUserActionTemplateJson(
  templateKey: UserActionTemplateKey,
): string {
  return userActionJson(buildUserActionTemplate(templateKey))
}

export function userActionTemplateKeyFromActionType(
  actionType: UserActionType,
): UserActionTemplateKey {
  return actionType
}

export function buildAccountEditUserActionJson(account: Account): string {
  return userActionJson(
    userAction(`ua-edit-${account.id}`, {
      action_type: "account_edit",
      id: account.id,
      configuration: account,
    } satisfies EditAccountConfiguration),
  )
}

export function buildUpdateHistoricalExchangesDataUserActionJson(
  accountId: string,
): string {
  return userActionJson(
    userAction(uniqueUserActionId(`ua-update-historical-${accountId}`), {
      action_type: "update_historical_exchanges_data",
      account_ids: [accountId],
    } satisfies UpdateHistoricalExchangesDataConfiguration),
  )
}

export function buildResetAccountTradingDataUserActionJson(
  accountId: string,
): string {
  return userActionJson(
    userAction(uniqueUserActionId(`ua-reset-account-trading-${accountId}`), {
      action_type: "reset_account_trading_data",
      account_ids: [accountId],
    } satisfies ResetAccountTradingDataConfiguration),
  )
}

export function buildExchangeConfigEditUserActionJson(
  config: ExchangeConfig,
): string {
  return userActionJson(
    userAction(`ua-edit-${config.id}`, {
      action_type: "exchange_config_edit",
      id: config.id,
      configuration: config,
    } satisfies EditExchangeConfigConfiguration),
  )
}

export function buildStrategyEditUserActionJson(strategy: Strategy): string {
  return userActionJson(
    userAction(`ua-edit-${strategy.id}`, {
      action_type: "strategy_edit",
      id: strategy.id,
      version: strategy.version,
      configuration: strategy,
    } satisfies EditStrategyConfiguration),
  )
}

export function buildAutomationStopUserActionJson(
  automationId: string,
): string {
  return userActionJson(
    userAction(uniqueUserActionId(`ua-stop-${automationId}`), {
      action_type: "automation_stop",
      id: automationId,
      cancel_orders: false,
    } satisfies StopAutomationConfiguration),
  )
}

export function buildAutomationRestartUserActionJson(
  automationId: string,
): string {
  return userActionJson(
    userAction(`ua-restart-${automationId}`, {
      action_type: "automation_restart",
      id: automationId,
    } satisfies RestartAutomationConfiguration),
  )
}

export function buildAutomationSignalUserActionJson(
  automationId: string,
  signalType: AutomationSignalType = "forced_trigger",
): string {
  return userActionJson(
    userAction(`ua-signal-${automationId}`, {
      action_type: "automation_signal",
      automation_id: automationId,
      signal_type: signalType,
    } satisfies SignalAutomationConfiguration),
  )
}

export function buildAutomationCreateUserActionJsonForAccount(
  account: Account,
): string {
  const automationName = account.name || "Automation"
  return userActionJson(
    userAction(`ua-create-automation-account-${account.id}`, {
      action_type: "automation_create",
      configuration: {
        ...sampleAutomationCreateConfiguration(),
        name: automationName,
        accounts: [{ id: account.id } satisfies AccountReference],
      },
    } satisfies CreateAutomationConfiguration),
  )
}

export function buildAutomationCreateUserActionJsonForStrategy(
  strategy: Strategy,
): string {
  const automationName = strategy.name || "Automation"
  return userActionJson(
    userAction(`ua-create-automation-strategy-${strategy.id}`, {
      action_type: "automation_create",
      configuration: {
        ...sampleAutomationCreateConfiguration(),
        name: automationName,
        strategy: {
          id: strategy.id,
          version: strategy.version,
          emit_signals: false,
        } satisfies StrategyReference,
      },
    } satisfies CreateAutomationConfiguration),
  )
}
