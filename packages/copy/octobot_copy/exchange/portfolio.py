import contextlib
import decimal
import typing

import octobot_commons.logging as commons_logging
import octobot_trading.personal_data as personal_data
import octobot_trading.constants as trading_constants

if typing.TYPE_CHECKING:
    import octobot_trading.exchanges


class PortfolioInterface:
    def __init__(self, exchange_manager: "octobot_trading.exchanges.ExchangeManager"):
        self._exchange_manager: "octobot_trading.exchanges.ExchangeManager" = exchange_manager

    @property
    def reference_market(self) -> str:
        return self._exchange_manager.exchange_personal_data.portfolio_manager.reference_market

    def get_holdings_ratio(
        self,
        coin: str,
        traded_symbols_only: bool = False,
        include_assets_in_open_orders: bool = False,
        coins_whitelist: typing.Optional[list] = None,
        use_available: bool = False,
    ) -> decimal.Decimal:
        ratio = self._exchange_manager.exchange_personal_data.portfolio_manager.portfolio_value_holder.get_holdings_ratio(
            coin,
            traded_symbols_only=traded_symbols_only,
            include_assets_in_open_orders=include_assets_in_open_orders,
            coins_whitelist=coins_whitelist,
            use_available=use_available,
        )
        return ratio if ratio is not None else trading_constants.ZERO

    def get_traded_assets_holdings_value(
        self,
        unit: str,
        coins_whitelist: typing.Optional[typing.Iterable] = None,
        use_available: bool = False,
    ) -> decimal.Decimal:
        portfolio_manager = self._exchange_manager.exchange_personal_data.portfolio_manager
        return portfolio_manager.portfolio_value_holder.get_traded_assets_holdings_value(
            unit, coins_whitelist, use_available=use_available,
        )

    def get_free_reference_market_holding(self, reference_market: str) -> decimal.Decimal:
        portfolio_manager = self._exchange_manager.exchange_personal_data.portfolio_manager
        return portfolio_manager.portfolio.get_currency_portfolio(reference_market).available

    def get_currency_portfolio_total(self, currency: str) -> decimal.Decimal:
        portfolio = self._exchange_manager.exchange_personal_data.portfolio_manager.portfolio
        return portfolio.get_currency_portfolio(currency).total

    def get_currency_portfolio_available(self, currency: str) -> decimal.Decimal:
        portfolio = self._exchange_manager.exchange_personal_data.portfolio_manager.portfolio
        return portfolio.get_currency_portfolio(currency).available

    async def refresh_portfolio(self) -> bool:
        return await self._exchange_manager.exchange_personal_data.portfolio_manager.refresh_real_trader_portfolio(
            force_manual_refresh=True
        )

    @contextlib.asynccontextmanager
    async def mirror_sync_available_updates(self):
        """
        On live trading, portfolio available is not updated on each order cancel/create.
        During mirror sync, temporarily track available locally (simulator semantics), then
        reconcile once from the exchange when the context exits.
        """
        portfolio_manager = self._exchange_manager.exchange_personal_data.portfolio_manager
        if portfolio_manager.enable_portfolio_available_update_from_order:
            yield
            return
        with portfolio_manager.disabled_portfolio_update_from_order(enable_available_funds_update=True):
            yield
        await self.refresh_portfolio()

    def _get_logger(self) -> commons_logging.BotLogger:
        return commons_logging.get_logger(self.__class__.__name__)
