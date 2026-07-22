# EliteQuant AI — API Keys & Secrets Setup

**Never commit real keys.** Use `.env` (gitignored) or a secrets manager in production.

## Recommended providers (MVP)

| Purpose | Provider | Env var | Notes |
|---------|----------|---------|--------|
| Equity bars (primary) | [Polygon.io](https://polygon.io) | `POLYGON_API_KEY` | Best quality US bars; check plan rate limits |
| Broker paper/live | [Alpaca](https://alpaca.markets) | `ALPACA_API_KEY`, `ALPACA_API_SECRET` | Paper URL default; live only after soak |
| Research bars (optional) | yfinance | _(none)_ | Free; not for live production decisions |
| News | Polygon News / NewsAPI | `POLYGON_API_KEY` or `NEWS_API_KEY` | Dual timestamps: `published_at`, `ingested_at` |
| X (Twitter) | X API v2 | `X_BEARER_TOKEN` | Optional sentiment; rate limits harsh |
| Reddit | Reddit API / PRAW | `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | Optional; noisy signal |
| Risk-free rate | FRED | `FRED_API_KEY` | Optional excess-return baseline |
| TradingView webhook | self-generated | `TV_WEBHOOK_SECRET` | HMAC-SHA256 of body; **not** in JSON |
| App JWT | self-generated | `JWT_SECRET` | Long random string |

## Local setup

```powershell
cd "D:\Projects\AI Stocks predictor"
copy .env.example .env
# Edit .env with your keys
```

### Minimal `.env` for paper development

```env
POLYGON_API_KEY=your_polygon_key
ALPACA_API_KEY=your_alpaca_key
ALPACA_API_SECRET=your_alpaca_secret
ALPACA_BASE_URL=https://paper-api.alpaca.markets
TV_WEBHOOK_SECRET=generate_long_random_hmac_secret
JWT_SECRET=generate_another_long_random
FF_PAPER_TRADING=true
FF_LIVE_TRADING=false
FF_TV_WEBHOOKS=false
```

## AWS / production (later)

- Store secrets in **AWS Secrets Manager** or **Doppler**
- Inject via ECS/K8s env — never bake into images
- Rotate `TV_WEBHOOK_SECRET` and broker keys quarterly
- Separate **paper** and **live** Alpaca credentials

## TradingView webhook auth

1. Alert posts JSON body (no secret field).  
2. Relay or custom backend computes:

```
X-EliteQuant-Signature = hex(HMAC_SHA256(body, TV_WEBHOOK_SECRET))
X-EliteQuant-Timestamp = unix_seconds
```

3. Server rejects if skew > 300s or signature mismatch / replayed `alert_id`.

## Indian equities note

- NSE symbols (e.g. `RELIANCE.NS`, `INFY.NS`) via yfinance for research; for production use a broker/data vendor that supports NSE (Zerodha/Upstox APIs, etc.) — **not wired in MVP**.
- US symbols via Polygon/Alpaca.

## Safety

Paper trade first. Live is default-off until soak checklist passes.  
**Not financial advice. Capital at risk.**
