# EliteQuant AI

Production-oriented **AI stock trading platform**: multi-timeframe technical confluence, news/sentiment path, LightGBM **meta-labeler**, hard **Risk Engine**, paper→live execution, TradingView webhooks, and a Next.js control plane.

> **Not financial advice.** Backtest targets (Sharpe >1.8, etc.) are **aspirational research goals**. Shipping uses weaker, baseline-relative gates. Live trading is **default-off**.

Full architecture: [`docs/DESIGN.md`](docs/DESIGN.md) (v1.2, design-reviewed).

---

## MVP decision path

```
Bars → Indicators → Confluence (A/B/C × LTF/ITF/HTF)
                  → Meta-labeler P(win|signal)   # BUY only for sizing
                  → RiskCheckedOrder             # only executable payload
                  → Paper / Live adapter
```

| Setup | Indicators |
|-------|------------|
| **A** | EMA(20/50/200) + RSI(14) + ATR |
| **B** | VWAP + SuperTrend + Volume/OBV |
| **C** | MACD(12,26,9) + BB(20,2) + ADX(14) |

- **Long-only**: `SELL` = reduce/close long  
- **RL (PPO MultiDiscrete)**: shadow until OOS beat  
- **TV webhooks**: HMAC header only (never secret in JSON body)

---

## Repo layout

```
apps/web/           Next.js dashboard
services/api/       FastAPI modular monolith
packages/
  common/           config + settings
  contracts/        Pydantic domain models
  indicators/       technical library
  ml_core/          confluence, gating, risk_engine
configs/defaults.yaml
docs/DESIGN.md
pine/               TradingView scaffold
runbooks/           paper soak checklist
docker-compose.yml  Postgres/Timescale, Redis, MinIO, MLflow
```

---

## Quick start (local)

### 1. Infrastructure (optional for pure unit tests)

```bash
cd "D:\Projects\AI Stocks predictor"
copy .env.example .env
docker compose up -d postgres redis minio mlflow
```

### 2. Python API

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# from repo root
set PYTHONPATH=packages;services/api
uvicorn app.main:app --app-dir services/api --reload --port 8000
```

- Health: http://localhost:8000/health  
- OpenAPI: http://localhost:8000/docs  
- Demo signal: `POST /api/v1/signals/demo` `{"symbol":"AAPL","p_win":0.68}`

### 3. Web UI

```bash
cd apps/web
npm install
set NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev
```

Open http://localhost:3000 — full trading desk:

| Route | Page |
|-------|------|
| `/` | Dashboard (paper equity, activity, signal→fill) |
| `/login` | Demo auth (`papertrade` password) |
| `/portfolio` | Positions, fills, flatten, reset $100k |
| `/charts` | Candlestick charts + signal overlay |
| `/signals` | Signal history |
| `/watchlist` | Quotes + add/remove |
| `/news` | Sentiment news desk (stub feed) |
| `/performance` | Analytics charts |
| `/backtest` | Backtest UI (mock report until engine) |
| `/risk` | Kill switch, limits, risk orders |
| `/settings` | Feature flags + paper/live arm |

WebSocket: `ws://localhost:8000/ws/v1/stream` (portfolio snapshots).

### 4. Tests

```bash
# repo root, venv active
set PYTHONPATH=packages;services/api
pytest -q
```

---

## Feature flags

| Flag | Default | Meaning |
|------|---------|---------|
| `FF_PAPER_TRADING` | true | Paper path allowed |
| `FF_LIVE_TRADING` | **false** | Live blocked until soak gate |
| `FF_RL_POLICY` | shadow | RL does not size/side |
| `FF_TV_WEBHOOKS` | false | Enable HMAC webhook |
| `FF_FINBERT` | false | Optional async NLP |

Paper soak before live: **≥60 trading days AND ≥100 closed trades** — see `runbooks/paper_soak_checklist.md`.

---

## Implementation roadmap (from design)

| Phase | PRs | Outcome |
|-------|-----|---------|
| **MVP** | 01–15 | Paper slice + thin UI |
| Soak | 20b | Hard promotion gate |
| Later | 12–13, 16–19, 21–22 | RL, full web, TV, live, K8s |

Current scaffold implements contracts, indicators, confluence, risk, API demo endpoints, web UI, Pine stub, and Compose baseline.

---

## Security notes

- Never put webhook secrets in alert JSON — use `X-EliteQuant-Signature` (HMAC-SHA256 of body)  
- Broker keys server-side only  
- Kill switch: cancel/block new; **no auto-flatten** unless `AUTO_FLATTEN_ON_HALT=true`

---

## License / disclaimer

Software is provided for research and educational use. Trading involves substantial risk of loss. Past backtests do not guarantee future results.
