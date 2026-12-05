Classifies finance posts from the Telegram channels listed in this evaluator configuration with the
[AssetFeed classifier](https://assetfeed.com/models/classifier?utm_source=drakkar-software-octobot&utm_medium=integration)
and turns the direction of each post into an evaluation.

Direction **long** gives -1 (buy), **short** gives 1 (sell) and **neutral** gives 0.
Posts labelled as promotion or ads are skipped. A post is used for a trading pair only when it mentions the
pair's base asset (for example BTC for BTC/USDT) or the cryptocurrency name.

Set the `ASSETFEED_API_KEY` environment variable to your AssetFeed API key. Keys are created at
[assetfeed.com/api-keys](https://assetfeed.com/api-keys?utm_source=drakkar-software-octobot&utm_medium=integration)
with an AssetFeed account. Plans and limits are on [assetfeed.com/pricing](https://assetfeed.com/pricing?utm_source=drakkar-software-octobot&utm_medium=integration).

Each classified post is sent to the AssetFeed API. OctoBot can only see messages from a chat/group where its
Telegram bot (in OctoBot configuration) has been invited, and the privacy mode of the bot must be disabled
to let it see group messages.
