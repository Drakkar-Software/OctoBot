import decimal
import typing

import octobot_commons.constants as common_constants
import octobot_trading.api as trading_api
import octobot_trading.personal_data as personal_data
import octobot_flow.repositories.exchange.base_exchange_repository as base_exchange_repository_import
import octobot_flow.repositories.exchange.channel_producer_ensure as channel_producer_ensure_module
import octobot_trading.constants as trading_constants
import octobot_trading.personal_data as trading_personal_data


class PortfolioRepository(base_exchange_repository_import.BaseExchangeRepository):

    @staticmethod
    def _portfolio_element_total(portfolio_element: dict):
        if common_constants.PORTFOLIO_TOTAL in portfolio_element:
            return portfolio_element[common_constants.PORTFOLIO_TOTAL]
        return portfolio_element["total"]

    @staticmethod
    def _portfolio_element_available(portfolio_element: dict):
        if common_constants.PORTFOLIO_AVAILABLE in portfolio_element:
            return portfolio_element[common_constants.PORTFOLIO_AVAILABLE]
        if "available" in portfolio_element:
            return portfolio_element["available"]
        raise KeyError(common_constants.PORTFOLIO_AVAILABLE)

    @staticmethod
    def forced_portfolio_config_from_content(
        portfolio_content: dict,
        *,
        include_available: bool,
    ) -> dict:
        if include_available:
            return {
                asset: {
                    common_constants.PORTFOLIO_AVAILABLE: PortfolioRepository._portfolio_element_available(
                        portfolio_element
                    ),
                    common_constants.PORTFOLIO_TOTAL: PortfolioRepository._portfolio_element_total(portfolio_element),
                }
                for asset, portfolio_element in portfolio_content.items()
            }
        return {
            asset: PortfolioRepository._portfolio_element_total(portfolio_element)
            for asset, portfolio_element in portfolio_content.items()
        }

    @classmethod
    async def ensure_temporary_balance_channel(cls, exchange_manager) -> None:
        await channel_producer_ensure_module.ensure_temporary_channel_producer(
            exchange_manager,
            trading_constants.BALANCE_CHANNEL,
            trading_personal_data.BalanceUpdater,
        )

    async def fetch_portfolio(self) -> dict[str, dict[str, decimal.Decimal]]:
        await self.ensure_temporary_balance_channel(self.exchange_manager)
        updater = typing.cast(
            trading_personal_data.BalanceUpdater,
            self.get_channel_updater(trading_constants.BALANCE_CHANNEL)
        )
        portfolio = await updater.fetch_portfolio()
        return personal_data.from_raw_to_formatted_portfolio(
            personal_data.filter_empty_values(portfolio), as_float=False
        ) # type: ignore

    async def fetch_and_apply_portfolio(self) -> dict[str, dict[str, decimal.Decimal]]:
        await self.ensure_temporary_balance_channel(self.exchange_manager)
        updater = typing.cast(
            trading_personal_data.BalanceUpdater,
            self.get_channel_updater(trading_constants.BALANCE_CHANNEL)
        )
        raw_portfolio = await updater.fetch_portfolio()
        filtered_portfolio = personal_data.filter_empty_values(raw_portfolio)
        decimal_balance = personal_data.parse_decimal_portfolio(filtered_portfolio)
        await self.exchange_manager.exchange_personal_data.handle_portfolio_update(
            decimal_balance,
            should_notify=False,
        )
        return trading_api.get_portfolio(self.exchange_manager, as_decimal=False)  # type: ignore
