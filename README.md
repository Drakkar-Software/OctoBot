# OctoBot - Free Open Source Crypto Trading Bot

[![PyPI](https://img.shields.io/pypi/v/OctoBot.svg?logo=pypi)](https://pypi.org/project/OctoBot)
[![Downloads](https://pepy.tech/badge/octobot/month)](https://pepy.tech/project/octobot)
[![Dockerhub](https://img.shields.io/docker/pulls/drakkarsoftware/octobot.svg?logo=docker)](https://hub.docker.com/r/drakkarsoftware/octobot)
[![OctoBot-CI](https://github.com/Drakkar-Software/OctoBot/workflows/OctoBot-CI/badge.svg)](https://github.com/Drakkar-Software/OctoBot/actions)
[![Ask DeepWiki](https://img.shields.io/badge/Ask-DeepWiki-2563EB)](https://deepwiki.com/Drakkar-Software/OctoBot)
[![OctoBot](https://img.shields.io/badge/dynamic/json.svg?&url=https://octobot.cloud/api/community/stats&query=$.total_bots&color=blue&label=Installed%20OctoBots)](https://www.octobot.cloud/trading-bot?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_installed_bots_badge)
[![Telegram Chat](https://img.shields.io/badge/telegram-chat-green.svg?logo=telegram&label=Telegram)](https://t.me/octobot_trading)
[![Discord](https://img.shields.io/discord/530629985661222912.svg?logo=discord&label=Discord)](https://discord.com/invite/vHkcb8W)
[![Telegram News](https://img.shields.io/badge/telegram-news-blue.svg?logo=telegram&label=Telegram)](https://t.me/OctoBot_Project)
[![Twitter](https://img.shields.io/twitter/follow/DrakkarsOctobot.svg?label=twitter&style=social)](https://x.com/DrakkarsOctoBot)
[![YouTube](https://img.shields.io/badge/YouTube-OctoBot-FF0000?logo=youtube&logoColor=white)](https://www.youtube.com/@octobot1134)

OctoBot is a **free, open-source crypto trading bot** for running Grid, DCA, and crypto basket strategies. Run OctoBot on your computer or server and use its **modern user interface**, built for **desktop and mobile**, to manage exchange accounts, launch automations, and follow your portfolio.  
Start in Demo mode with simulated funds and switch to live trading when you’re ready.

![OctoBot welcome screen with passkey setup and an option to open an existing wallet](../assets/readme/octobot-welcome-screen.png)

## Quick start: run your first demo automation

Download the [OctoBot executable](https://github.com/Drakkar-Software/OctoBot/releases) for your platform and follow the [getting-started guide](https://www.octobot.cloud/en/guides/octobot?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_hero). On the machine running the node, open the desktop app or go to `http://localhost:8000`.

[Create a demo exchange account](https://www.octobot.cloud/en/guides/connect-an-exchange-account?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_connect_exchange), then [launch an automation with simulated funds](https://www.octobot.cloud/en/guides/run-your-first-demo-automation?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_first_demo). [Open your automation](https://www.octobot.cloud/en/guides/manage-your-automations?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_manage_automations) to see its orders and trades.

To use OctoBot from a phone or another computer, follow the [Node Connect Guide](https://www.octobot.cloud/en/guides/octobot-installation/node-connect-guide?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_node_connect). Your node keeps running the automations while it’s online. You can close the browser or desktop app and return to it later.

## Open source crypto trading bot with a modern user interface

Your OctoBot node runs your strategies and connects to your exchanges. The [modern OctoBot interface](https://www.octobot.cloud/en/guides/octobot?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_new_interface) works on **desktop and in the mobile app**, so you have one place to see your accounts, portfolio, and automations. You choose where the node runs and keep control of your keys. Use Demo to try strategies with paper trading and Live to manage real exchange accounts.

## Automate your trading strategies

![Strategy explorer in Demo mode, with searchable shared strategies](../assets/readme/octobot-strategy-explorer.png)

### Grid trading bot

A Grid places buy and sell orders at intervals within a price range you choose. As the price moves through the grid, orders can fill at different levels. When you [configure a Grid automation](https://www.octobot.cloud/en/guides/grid-automation?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_grid_automation), you set the price range and the number of grid levels.

![A running Grid in Demo mode, with portfolio allocation and order and trade counts](../assets/readme/octobot-running-grid-overview.png)

### DCA trading bot

Dollar-cost averaging (DCA) spreads purchases across time by buying at regular intervals. When you [configure a DCA automation](https://www.octobot.cloud/en/guides/dca-automation?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_dca_automation), choose how much to buy and how often. You can also set a percentage profit target for the automation to sell.

### Crypto basket trading bot

A crypto basket holds several cryptocurrencies at target weights, similar to the allocation in a stock index fund. When you [configure a crypto basket](https://www.octobot.cloud/en/guides/basket-automation?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_basket_automation), you pick the assets and weights. OctoBot can buy or sell when the portfolio drifts far enough from that allocation to rebalance it.

### AI trading bot

**AI trading support is coming soon to the new OctoBot.** The [classic AI trading mode in Manual OctoBot](https://www.octobot.cloud/en/guides/octobot-trading-modes/chatgpt-trading?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_ai_manual) can use market data as input to models such as ChatGPT. You can also use models hosted through Ollama.

### TradingView trading bot

**TradingView support is coming soon to the new OctoBot.** Today you can [set up TradingView webhook alerts in Manual OctoBot](https://www.octobot.cloud/en/guides/octobot-interfaces/tradingview/using-a-webhook?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_tradingview_manual) to act on signals from an indicator or a Pine Script strategy.

### Market Making trading bot

Market making places buy and sell orders on both sides of a market to help provide liquidity. Token teams can explore the [OctoBot market-making project](https://github.com/Drakkar-Software/OctoBot-market-making) or the [self-service market-making platform](https://market-making.octobot.cloud?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_market_making).

![OctoBot market-making dashboard showing buy and sell orders](https://raw.githubusercontent.com/Drakkar-Software/OctoBot-Market-Making/master/docs/octobot-market-making-dashboard-with-buy-and-sell-orders.png)

### Institutional custom strategies

For a commercial license or custom strategy development, contact [contact@drakkar.software](mailto:contact@drakkar.software).

### Your trading bot for Binance, Coinbase, Hyperliquid and 15+ other exchanges

OctoBot integrates with exchanges through [CCXT](https://github.com/ccxt/ccxt) and dedicated connectors. Featured exchanges include **Binance**, **Coinbase**, **Hyperliquid**, **Kraken** and **OKX**. Other integrations include Bybit, MEXC, KuCoin, CoinRabbit and HollaEx. The [full exchange directory](https://www.octobot.cloud/en/guides/exchanges?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_exchanges) lists supported markets and setup instructions.

![OctoBot supported exchange logos](../assets/list-of-octobot-supported-exchanges-including-binance-coinbase-hyperliquid-mexc-and-more.png)

## Installing OctoBot, open source crypto trading bot

### Using the OctoBot Executable

The executable is the quickest way to try OctoBot. Choose the download for your system from [GitHub Releases](https://github.com/Drakkar-Software/OctoBot/releases). The [installation overview](https://www.octobot.cloud/en/guides/octobot-installation/install-octobot-on-your-computer?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=install_octobot_on_your_computer) covers the other ways to run OctoBot.

### Using the OctoBot Docker image

Use the [OctoBot Docker image](https://hub.docker.com/r/drakkarsoftware/octobot). On a machine with Docker and a Bash-style shell:

```bash
docker run -d --name octobot \
  -p 127.0.0.1:8000:8000 \
  -v "$(pwd)/user:/octobot/user" \
  -v "$(pwd)/tentacles:/octobot/tentacles" \
  -v "$(pwd)/logs:/octobot/logs" \
  drakkarsoftware/octobot:stable
```

Open [localhost:8000](http://localhost:8000) on the machine running the container. For Docker Compose, image tags, and remote access, see the [Docker installation guide](https://www.octobot.cloud/en/guides/octobot-installation/install-octobot-with-docker-video?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_docker_installation).

### Installing OctoBot using Python

Use **Python 3.13** to [install OctoBot from source with Python and Git](https://www.octobot.cloud/en/guides/octobot-installation/install-octobot-with-python-and-git?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_python_installation).

### Deploying OctoBot with one click on DigitalOcean

Launch OctoBot from the [DigitalOcean Marketplace](https://marketplace.digitalocean.com/apps/octobot) and follow the [DigitalOcean installation guide](https://www.octobot.cloud/en/guides/octobot-installation/cloud-install-octobot-on-digitalocean?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=cloud_install_octobot_on_digitalocean) to configure your node.

[![Deploy on DigitalOcean](https://mp-assets1.sfo2.digitaloceanspaces.com/deploy-to-do/do-btn-blue.svg)](https://marketplace.digitalocean.com/apps/octobot)

You can also [install OctoBot on a Raspberry Pi](https://www.octobot.cloud/en/guides/octobot-installation/install-octobot-on-raspberry-pi?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=install_octobot_on_raspberry_pi).

### Minimum hardware requirements

- CPU: 1 core at 1 GHz
- RAM: 250 MB
- Disk: 1 GB

## OctoBot on mobile

The whole OctoBot interface is available both on desktop on mobile mobile via the OctoBot app. Install the app, connect it to your self-hosted node via [Node Connect](https://www.octobot.cloud/en/guides/octobot-installation/node-connect-guide?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_node_connect), and manage automations, accounts and your portfolio from from phone.

<p align="middle">
  <img src="../assets/readme/octobot-mobile-welcome.png" height="414" alt="OctoBot modern mobile welcome screen">
  &nbsp;&nbsp;&nbsp;&nbsp;
  <img src="../assets/readme/octobot-mobile-running-basket-overview.png" height="414" alt="OctoBot modern mobile basket automation overview with portfolio allocation">
</p>

<p align="middle">
    <a href='https://apps.apple.com/us/app/octobot-crypto-investment/id6502774175?utm_source=octobot-github&utm_media=readme&utm_content=mobile-app-img'><img alt='Get the OctoBot app on the Apple Play Store' src='../assets/apple_store.png' height="50px"/></a>
    <a href='https://play.google.com/store/apps/details?id=com.drakkarsoftware.octobotapp&utm_source=octobot-github&utm_media=readme&utm_content=mobile-app-img'><img alt='Get the OctoBot app on Google Play' src='https://play.google.com/intl/en_us/badges/images/generic/en_badge_web_generic.png' height="50px"/></a>
</p>

## Manual OctoBot

Start [Manual OctoBot](https://www.octobot.cloud/en/guides/manual-octobot?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_manual_octobot) from your node for classic strategy configuration, backtesting, Telegram workflows, or TradingView webhook alerts. The classic web interface normally starts on port `5001` or higher for additional instances.

[![Watch the original OctoBot video for a tour of the classic interface](../assets/meet_octobot_preview.png)](https://www.youtube.com/watch?v=TJUU62e1jR8)

### Live and backtesting trading strategies automation

Paper trading runs a strategy against the live market with simulated funds. When you [backtest a strategy in Manual OctoBot](https://www.octobot.cloud/en/guides/octobot-usage/backtesting?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_manual_backtesting), you use historical market data and a simulated portfolio to see how it would have behaved over a past period.

![Example grid trading backtesting report in Manual OctoBot](../assets/backtesting_report.jpg)

## How to contribute to OctoBot

Pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for the contribution process. The [For developers guides](https://www.octobot.cloud/en/guides/developers?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_developers) cover the development environment, tentacles, and OctoBot Script.

### Contribute to OctoBot from a local IDE

The [developer environment guide](https://www.octobot.cloud/en/guides/octobot-developers-environment/setup-your-environment?utm_source=github&utm_medium=dk&utm_campaign=regular_open_source_content&utm_content=readme_dev_setup) walks you through local setup with VS Code or PyCharm.

### Contribute to OctoBot from Ona (formerly Gitpod)

[![Contribute from Ona](https://gitpod.io/button/open-in-gitpod.svg)](https://gitpod.io/#https://github.com/Drakkar-Software/OctoBot)

## Disclaimer

Do not risk money which you are afraid to lose. USE THE SOFTWARE AT YOUR OWN RISK. THE AUTHORS AND ALL AFFILIATES ASSUME NO RESPONSIBILITY FOR YOUR TRADING RESULTS. 

Always start by running a trading bot in simulation mode and do not engage money
before you understand how it works and what profit/loss you should expect.

Please feel free to read the source code and understand the mechanism of this bot.

## Sponsors

<table>
<tr>
<td>Special thanks to <a href="https://www.chatwoot.com/" target="_blank">Chatwoot</a> for helping us assist the users of OctoBot.</td>
<td><a href="https://github.com/chatwoot/chatwoot" target="_blank"><p align="center"><img src="https://raw.githubusercontent.com/chatwoot/chatwoot/develop/public/brand-assets/logo.svg" width="500px"></p></a></td>
</tr>
<tr>
<td>Huge thank you to <a href="https://www.scaleway.com" target="_blank">Scaleway</a> for hosting OctoBot's cloud services.</td>
<td><a href="https://www.scaleway.com" target="_blank"><p align="center"><img src="https://raw.githubusercontent.com/Drakkar-Software/OctoBot/assets/scaleway.svg" width="500px"></p></a></td>
</tr>
<tr>
<td>A big thank you to <a href="https://sentry.io/welcome/" target="_blank">Sentry</a> for helping us identify and understand errors in OctoBot to make it better.</td>
<td><a href="https://sentry.io/welcome/" target="_blank"><p align="center"><img src="https://raw.githubusercontent.com/Drakkar-Software/OctoBot/assets/sentry.png" width="500px"></p></a></td>
</tr>
</table>

## License

GNU General Public License v3.0 or later.

See [GPL-3.0 LICENSE](https://github.com/Drakkar-Software/OctoBot/blob/master/LICENSE) to see the full text.

## Give a boost to OctoBot

Do you like what we are building with OctoBot? Consider giving us a star ⭐ to boost the project's visibility! 

And join us on the OctoBot channels.

[![Telegram Chat](https://img.shields.io/badge/telegram-chat-green.svg?logo=telegram&label=Telegram)](https://t.me/octobot_trading)
[![Discord](https://img.shields.io/discord/530629985661222912.svg?logo=discord&label=Discord)](https://discord.com/invite/vHkcb8W)
[![Telegram News](https://img.shields.io/badge/telegram-news-blue.svg?logo=telegram&label=Telegram)](https://t.me/OctoBot_Project)
[![Twitter](https://img.shields.io/twitter/follow/DrakkarsOctobot.svg?label=twitter&style=social)](https://x.com/DrakkarsOctoBot)
[![YouTube](https://img.shields.io/badge/YouTube-OctoBot-FF0000?logo=youtube&logoColor=white)](https://www.youtube.com/@octobot1134)
