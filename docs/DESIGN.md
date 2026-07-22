# EliteQuant AI — Production-Grade AI Stock Trading Platform

| Field | Value |
|-------|--------|
| **Document Title** | EliteQuant AI System Design |
| **Author** | Systems Architecture Team |
| **Date** | 2026-07-19 |
| **Status** | Draft |
| **Version** | 1.2 (meta-labeling + barrier defaults) |
| **Project Path** | `D:\Projects\AI Stocks predictor` |
| **Audience** | Senior engineers, ML engineers, quant developers, security/compliance reviewers |

---

## Overview

EliteQuant AI is a greenfield, production-grade AI-powered stock trading platform designed to maximize long-term risk-adjusted returns while strictly minimizing downside through adaptive risk management, market-regime awareness, and high-confidence signal gating. The system fuses **news/sentiment**, **technical multi-timeframe confluence**, and **machine learning** into a decision pipeline that emits BUY / SELL / HOLD signals with confidence percentages, position size, stop-loss, and take-profit.

**MVP decision path (normative):** multi-timeframe confluence rules + calibrated supervised models (LightGBM primary) + hard Risk Engine. **Reinforcement learning (PPO, MultiDiscrete)** is trained and run in **shadow** until it beats supervised+confluence on walk-forward OOS; only then may it become primary. Hierarchical / multi-agent RL is out of MVP scope.

The architecture starts as a **modular monolith** (single FastAPI process, logical modules) on **Docker Compose**, with a monorepo that can later split into services. It spans data ingestion, feature computation, model inference, risk, paper/live broker execution (Alpaca first), TradingView Pine + HMAC webhooks, walk-forward backtesting, and a Next.js web app. Evaluation uses **aspirational research targets** (e.g. Sharpe >1.8) and separate, weaker **minimum ship gates** with baseline comparisons—not marketing promises. Guardrails against overfitting, look-ahead bias, and regulatory misuse are first-class.

---

## Normative Implementation Defaults

Until open product questions are formally resolved, implementers **must** use these defaults so PR-01+ are unblocked.

| Topic | Default (normative for MVP) |
|-------|----------------------------|
| **Deployment model** | Single-operator (one account / one organization); no multi-tenant schema |
| **Auth** | Auth.js (NextAuth) credentials or OAuth for web; API JWT for services; RBAC roles in-app |
| **Universe** | US equities, top **100** by 20-day ADV, min price $5, exclude OTC; configurable list in DB |
| **Direction** | **Long-only**; `SELL` = reduce/close long only (no short open) |
| **Base bar / TF stack** | Base **15m**; **LTF=15m, ITF=1h, HTF=1d** |
| **ML MVP** | LightGBM **meta-labeler** (P(win\|confluence signal)) + rules confluence; FinBERT optional/async; LSTM/TabNet later |
| **RL MVP** | Single-symbol **PPO + MultiDiscrete** env; shadow until promotion; no multi-algo vote |
| **Triple-barrier / stops** | `tb_pt_atr=2.0`, `tb_sl_atr=1.0`, `tb_max_bars=26` on **15m** base; regime `k_sl`/`k_tp` table (see Risk); same multiples for labels & live unless stress-tested |
| **Sentiment MVP** | Keyword/VADER-style polarity stub first; FinBERT as optional upgrade PR |
| **Compute** | CPU-first; GPU optional for FinBERT/sequence models later |
| **Cloud** | Local Compose first; **AWS-shaped** IaC only when leaving laptop (S3/Secrets Manager patterns) |
| **Feature store** | Custom dual-write (Redis online + Parquet offline); Feast deferred |
| **Broker** | Alpaca paper first; Alpaca live later; IBKR adapter stub only |
| **Live signal sources** | **Confirm mode** default: native ML/rules required; TV-primary allowed in paper/shadow only |
| **Webhook auth** | **HMAC-SHA256 only**; never put secret in JSON body |
| **Paper soak** | **≥60 trading days AND ≥100 closed paper trades** (continue past 60d until 100 trades); 90 calendar days = soft plan only |
| **Process topology** | Modular monolith `services/api` + workers until paper works; split services post-MVP |
| **pgvector** | **Deferred**; store embeddings as `BYTEA` or skip until needed |
| **Vendor spikes** | Before PR-03/14/19: validate Polygon limits, Alpaca brackets, TV webhook signing/payload |

Open questions remain for product override; they do **not** block scaffold.

---

## Background & Motivation

### Current State

This is an **empty greenfield project**. There is no legacy trading stack, feature store, or model registry to migrate. The design optimizes for:

- **Complexity budget:** Compose + modular monolith until paper trading works on a small universe
- Reproducible ML (data versioning, experiment tracking, model registry)
- Safe progression: research → backtest → paper soak → live with kill switches
- Operator transparency: every signal explainable (confluence breakdown, regime, confidence)

### Pain Points the Platform Addresses

| Pain Point | How EliteQuant Addresses It |
|------------|----------------------------|
| Single-model fragility | Rules confluence + supervised model + optional RL shadow/promotion path |
| News ignored or ad-hoc | Sentiment features (stub → FinBERT); fused into confluence and ML state |
| Overtrading / low conviction | Confidence calibration + minimum confluence thresholds |
| Static risk rules | Vol-target / fractional Kelly sizing, adaptive stops, portfolio kill switches |
| Backtests that lie | Walk-forward, costs/slippage, purged CV, embargo, leakage checklist, baselines |
| Siloed tools | Unified app: charts, signals, portfolio, backtest, TradingView webhooks |

### Product Thesis

Long-horizon risk-adjusted performance improves when (1) **regime** is estimated continuously, (2) only **confluent high-confidence** setups are traded, (3) **position size** is risk-budgeted, and (4) optional **RL policies** may later improve decisions if—and only if—they beat supervised+rules on honest OOS evaluation.

### Complexity Budget (MVP)

| In MVP | Explicitly deferred |
|--------|---------------------|
| Docker Compose (Postgres+Timescale, Redis, MinIO; Redpanda optional—can use Redis Streams or in-process queues first) | Full Kafka ops at day one if team is solo |
| Single FastAPI app with modules: ingestion, features, signal, risk, execution, backtest | 8 independently deployed microservices |
| LightGBM + confluence rules + Risk Engine | LSTM + TabNet + FinBERT + RL all required to paper-trade |
| 10–100 symbols | 500–2000 symbol production scan |
| Next.js thin ops UI or CLI early; full charts by MVP web PR | Full multi-tenant SaaS |
| MLflow local tracking | Ray cluster, K8s, Terraform |
| Alpaca paper | IBKR live, multi-broker routing |

**Success criterion for MVP cut:** one engineer can run `docker-compose up` and paper-trade a ≤10-symbol universe with rules+LightGBM+risk (RL/TV/live flags off).

---

## Goals & Non-Goals

### Goals

1. Deliver production architecture for data → features → models → risk → execution → UI.
2. Emit actionable signals: side, confidence %, size, stop-loss, take-profit, rationale.
3. Support multi-timeframe technical confluence (EMA/RSI/ATR, VWAP/SuperTrend/OBV, MACD/BB/ADX) with **deterministic scoring rules**.
4. Integrate TradingView (Pine + HMAC webhooks) with live **confirm-mode** default.
5. Provide walk-forward backtesting (costs, slippage) and paper trading with a **hard paper soak gate** before live.
6. Enable continuous improvement via model registry; online learning post-MVP.
7. Meet profile-based system SLOs; report trading KPIs honestly vs baselines.
8. Ship via incremental PRs with clear **MVP vs later** and effort tags.

### Non-Goals

- Guaranteed live profitability or any promise of returns.
- HFT / sub-millisecond market making.
- Full multi-asset crypto/FX/options from day one.
- Automated tax filing, RIA product, or consumer banking.
- Training foundation LLMs from scratch.
- Replacing human oversight for live capital.
- **Requiring RL, sequence models, or FinBERT to reach first paper trades.**
- Multi-tenant SaaS, K8s production, or multi-algo RL ensembles in MVP.

---

## Proposed Design

### High-Level System Architecture (Target / Logical)

Logical modules may run in one process for MVP; dashed boxes indicate later split.

```mermaid
flowchart TB
  subgraph Clients
    WEB[Next.js Web App]
    TV[TradingView Charts / Pine]
    OPS[Ops CLI]
  end

  subgraph Edge
    GW[API / BFF<br/>Next.js + FastAPI modular monolith]
    AUTH[Auth.js + RBAC]
    WH[Webhook Ingress<br/>HMAC-SHA256 header only]
  end

  subgraph CoreModules["Core modules (monolith MVP → services later)"]
    SIG[Signal]
    RISK[Risk Engine]
    PORT[Portfolio]
    BT[Backtest]
    EXEC[Execution]
    NOTIFY[Notify]
  end

  subgraph MLPlatform
    FEAT[Features]
    REGIME[Regime GMM]
    SUP[Supervised LightGBM+]
    UNSUP[Anomaly AE optional]
    RL[PPO policy shadow/promoted]
    GATE[Gating / Fusion]
    MREG[MLflow Registry]
  end

  subgraph DataPlane
    ING[Ingestion workers]
    BUS[Queue: Redis Streams or Redpanda]
    PG[(PostgreSQL + TimescaleDB)]
    REDIS[(Redis online features)]
    OBJ[(MinIO / S3)]
  end

  subgraph External
    MD[Polygon / Alpaca / Yahoo research]
    NEWS[News APIs]
    BRK[Alpaca paper/live]
  end

  WEB --> GW
  TV --> WH
  OPS --> GW
  GW --> AUTH
  GW --> SIG
  GW --> PORT
  GW --> BT
  WH --> SIG
  SIG --> FEAT
  SIG --> GATE
  GATE --> REGIME
  GATE --> SUP
  GATE --> RL
  SIG --> RISK
  RISK --> EXEC
  EXEC --> BRK
  EXEC --> PORT
  ING --> BUS
  MD --> ING
  NEWS --> ING
  BUS --> FEAT
  FEAT --> PG
  FEAT --> REDIS
  MREG --> GATE
  PORT --> PG
  BT --> OBJ
```

### Monorepo Layout (Target)

```
D:\Projects\AI Stocks predictor\
├── apps/
│   └── web/                 # Next.js App Router
├── services/
│   ├── api/                 # Modular monolith FastAPI (MVP entrypoint)
│   │   └── modules/         # ingestion, features, signal, risk, execution, backtest
│   ├── workers/             # Celery/RQ or asyncio workers (ingest, features)
│   └── rl_train/            # PPO training jobs (offline)
├── packages/
│   ├── common/
│   ├── indicators/          # Shared defaults + golden tests
│   ├── ml_core/             # Models, gating, calibration
│   └── contracts/           # Pydantic schemas + confluence config + feature schema versions
├── configs/
│   └── defaults.yaml        # Normative indicator/confluence/risk/TF defaults
├── infra/
│   └── docker/
├── research/
├── pine/
├── docs/
│   └── DESIGN.md
├── runbooks/                # Ops outlines pre-live
├── docker-compose.yml
└── README.md
```

### Component Responsibilities

| Component | Responsibility | MVP hosting |
|-----------|----------------|-------------|
| **Web** | Dashboard, charts, signals, risk console, disclaimers | `apps/web` |
| **API monolith** | REST/WS, auth, all domain modules | `services/api` |
| **Ingestion** | Bars, CA, news normalize | worker process |
| **Features** | Indicators, sentiment, online/offline | module + worker |
| **Signal** | Confluence + supervised (+ RL if promoted) | module |
| **Risk** | Size, limits, `RiskCheckedOrder`, kill switch | module |
| **Execution** | Paper/live adapters; **rejects without RiskCheckedOrder** | module |
| **Backtest** | Walk-forward, costs, reports | module + job |
| **RL Train** | Offline PPO; shadow eval | `services/rl_train` |
| **Model Registry** | MLflow stages | local Compose volume / S3 later |

### Tech Stack Choices (with Rationale)

| Layer | Choice | Rationale |
|-------|--------|-----------|
| Frontend | **Next.js 14+, React, TS, Tailwind, shadcn/ui** | Product UX + BFF routes |
| Charts | **Lightweight Charts** + optional TV widget | Performance; Pine users keep TV |
| Backend | **FastAPI modular monolith** | ML adjacency; split later |
| Jobs | **RQ/Celery + Redis** | Simple app jobs |
| Streaming MVP | **Redis Streams** (or in-process); **Redpanda optional** | Avoid Kafka tax until needed |
| DB | **PostgreSQL 16 + TimescaleDB** | Relational + OHLCV hypertables |
| Cache / online features | **Redis 7** | Feature vectors, dedupe, halt flag |
| Object store | **MinIO / S3** | Parquet, models, reports |
| Feature store | **Custom dual-write** | Feast deferred |
| ML tracking | **MLflow** | Staging → Production |
| Supervised MVP | **LightGBM** | Strong tabular, CPU-friendly |
| Supervised later | PyTorch seq, TabNet, XGBoost | After baseline ships |
| NLP | Stub polarity → **FinBERT async** | Bar path never blocks on GPU |
| Unsupervised | sklearn GMM; AE optional | Regime labels |
| RL | **Ray RLlib or SB3 PPO**, MultiDiscrete | Single algo MVP |
| Containers | **Docker Compose until paper works** | K8s only post-MVP need |
| Observability | Structured logs + Prometheus metrics (Grafana optional) | Full OTEL stack can wait |
| Auth | **Auth.js** | Keycloak/Clerk only if multi-user demand |
| Secrets | `.env` local; **AWS Secrets Manager / Doppler** in cloud | Never in frontend |

---

## Data Layer

### Sources

| Domain | Providers | Cadence | Notes |
|--------|-----------|---------|-------|
| Equities bars | **Polygon** primary, Alpaca, Yahoo research-only | 15m / 1h / 1d MVP | Spike plan limits before PR-03 |
| Corporate actions | Polygon / vendor | Daily | Point-in-time adjustment |
| News | Polygon News / RSS | Real-time | Dual timestamps: `published_at`, `ingested_at` |
| Risk-free rate | FRED | Daily | Excess return |
| Sector map | Static GICS-like map in `instruments.sector` | Manual/CSV seed | Required for sector exposure limits |
| Earnings blackout | Optional calendar vendor or manual flags | — | Feature `earnings_blackout` |

### Ingestion Pipeline

```mermaid
flowchart LR
  MD[Market APIs] --> P1[Bar client]
  NEWS[News APIs] --> P2[News worker]
  P1 --> N1[Normalize + QA]
  P2 --> N2[Normalize + ingest_ts]
  N1 --> BUS[Redis Streams / Redpanda]
  N2 --> BUS
  BUS --> C1[Bar consumer]
  BUS --> C2[News consumer async sentiment]
  C1 --> TS[(Timescale bars)]
  C2 --> PG[(news_articles)]
  C1 --> FE[Feature compute]
  C2 --> FE
  FE --> OFF[(Parquet offline)]
  FE --> ON[(Redis online)]
```

**News path:** sentiment is **async**. Bar feature freshness SLO does not wait on FinBERT.

### Data Quality Gates

- Missing bar ratio thresholds; gap detection; display fill ≠ training fill
- All timestamps **UTC**
- Split-adjusted prices validated vs CA as-of table
- Outlier returns flagged with audit
- News dedupe by URL/hash; ticker tag confidence

### Leakage Checklist (Normative)

| Control | Default |
|---------|---------|
| Label horizons H | Meta-label triple-barrier on **base 15m** with `tb_max_bars=26` (vertical); research may also report multi-horizon stats |
| **Embargo** | ≥ **max label horizon** (e.g. ≥5 trading days when H includes 5d) between train and test folds |
| Purged walk-forward | Purge any sample whose label window overlaps test |
| HTF features | Use only **completed** HTF bars (e.g. prior day close for 1d); never partial forming HTF candle in train labels |
| Multi-TF join clock | Feature vector at time t uses bars with `ts <= t` only; unit test: shift future bars → labels/features change |
| News join (live parity) | Production features join on **`ingested_at <= t`**; research may use `published_at` with explicit flag `research_published_at` |
| Corporate actions | Adjust history with CA effective as-of; no future split knowledge |
| Offline panel clock | Materialize as-of snapshots; same code path as online feature functions |
| Feature schema | Versioned in `packages/contracts` (`FeatureSchemaV1`, …); Redis key includes schema version |
| Train/serve skew | Shared `packages/indicators` + `ml_core` decision kernel; CI compares offline vs online vector on fixture |
| Automated test | Shuffle/leak injection test must fail training pipeline if future data available |

### Storage Schema (Core + MVP Extensions)

**Timescale hypertables**

```sql
CREATE TABLE bars (
  symbol      TEXT NOT NULL,
  timeframe   TEXT NOT NULL,
  ts          TIMESTAMPTZ NOT NULL,
  open        DOUBLE PRECISION NOT NULL,
  high        DOUBLE PRECISION NOT NULL,
  low         DOUBLE PRECISION NOT NULL,
  close       DOUBLE PRECISION NOT NULL,
  volume      DOUBLE PRECISION NOT NULL,
  vwap        DOUBLE PRECISION,
  source      TEXT NOT NULL,
  UNIQUE (symbol, timeframe, ts)
);
SELECT create_hypertable('bars', 'ts', if_not_exists => TRUE);
-- Retention / compression (defaults)
-- compress after 7 days; retain 1m bars 180d, 1d bars 10y (tune in ops)

CREATE TABLE feature_snapshots (
  symbol      TEXT NOT NULL,
  ts          TIMESTAMPTZ NOT NULL,
  feature_set TEXT NOT NULL,
  schema_version TEXT NOT NULL,
  features    JSONB NOT NULL,
  UNIQUE (symbol, feature_set, schema_version, ts)
);
```

**Relational**

```sql
CREATE TABLE users (
  id UUID PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  role TEXT NOT NULL,  -- viewer|trader|risk_admin|ml_admin|owner
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE accounts (
  id TEXT PRIMARY KEY,           -- single-operator default: 'default'
  display_name TEXT,
  execution_mode TEXT NOT NULL DEFAULT 'PAPER',  -- PAPER|LIVE
  broker TEXT,
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE instruments (
  symbol TEXT PRIMARY KEY,
  exchange TEXT,
  asset_class TEXT,
  sector TEXT,                   -- for exposure limits
  is_tradable BOOLEAN DEFAULT TRUE,
  meta JSONB
);

CREATE TABLE news_articles (
  id UUID PRIMARY KEY,
  source TEXT,
  published_at TIMESTAMPTZ,
  ingested_at TIMESTAMPTZ NOT NULL,
  title TEXT,
  body TEXT,
  url TEXT UNIQUE,
  tickers TEXT[],
  sentiment_score DOUBLE PRECISION,
  sentiment_conf DOUBLE PRECISION,
  embedding BYTEA,               -- optional; pgvector deferred
  raw JSONB
);

CREATE TABLE signals (
  id UUID PRIMARY KEY,
  account_id TEXT REFERENCES accounts(id),
  symbol TEXT NOT NULL,
  ts TIMESTAMPTZ NOT NULL,
  side TEXT CHECK (side IN ('BUY','SELL','HOLD')),
  confidence DOUBLE PRECISION,
  size_pct DOUBLE PRECISION,
  stop_loss DOUBLE PRECISION,
  take_profit DOUBLE PRECISION,
  regime TEXT,
  confluence JSONB,
  model_versions JSONB,
  rationale TEXT,
  source TEXT,                   -- native|tradingview|manual
  execution_mode TEXT
);

CREATE TABLE risk_limits (
  account_id TEXT PRIMARY KEY REFERENCES accounts(id),
  max_position_pct DOUBLE PRECISION DEFAULT 0.05,
  max_gross_exposure DOUBLE PRECISION DEFAULT 1.0,
  max_sector_exposure DOUBLE PRECISION DEFAULT 0.25,
  max_daily_loss_pct DOUBLE PRECISION DEFAULT 0.02,
  max_drawdown_soft DOUBLE PRECISION DEFAULT 0.10,
  max_drawdown_hard DOUBLE PRECISION DEFAULT 0.15,
  max_open_positions INT DEFAULT 10,
  max_trades_per_day INT DEFAULT 20,
  target_vol_annual DOUBLE PRECISION DEFAULT 0.15,
  kelly_fraction DOUBLE PRECISION DEFAULT 0.25,
  auto_flatten_on_halt BOOLEAN DEFAULT FALSE,
  limits_version INT NOT NULL DEFAULT 1,
  updated_at TIMESTAMPTZ
);

CREATE TABLE kill_switch_state (
  account_id TEXT PRIMARY KEY,
  engaged BOOLEAN NOT NULL DEFAULT FALSE,
  reason TEXT,
  engaged_at TIMESTAMPTZ,
  engaged_by TEXT
);

CREATE TABLE orders (
  id UUID PRIMARY KEY,
  account_id TEXT NOT NULL,
  client_order_id TEXT UNIQUE NOT NULL,
  signal_id UUID REFERENCES signals(id),
  risk_checked_order_id UUID,
  broker TEXT,
  symbol TEXT,
  side TEXT,
  qty DOUBLE PRECISION,
  order_type TEXT,
  status TEXT,
  execution_mode TEXT NOT NULL,  -- PAPER|LIVE
  stop_loss DOUBLE PRECISION,
  take_profit DOUBLE PRECISION,
  submitted_at TIMESTAMPTZ,
  filled_avg_price DOUBLE PRECISION,
  raw JSONB
);

CREATE TABLE fills (
  id UUID PRIMARY KEY,
  order_id UUID REFERENCES orders(id),
  broker_fill_id TEXT,
  ts TIMESTAMPTZ,
  qty DOUBLE PRECISION,
  price DOUBLE PRECISION,
  raw JSONB
);

CREATE TABLE positions (
  account_id TEXT,
  symbol TEXT,
  qty DOUBLE PRECISION,
  avg_price DOUBLE PRECISION,
  unrealized_pnl DOUBLE PRECISION,
  updated_at TIMESTAMPTZ,
  PRIMARY KEY (account_id, symbol)
);

CREATE TABLE portfolio_snapshots (
  account_id TEXT,
  ts TIMESTAMPTZ,
  equity DOUBLE PRECISION,
  cash DOUBLE PRECISION,
  exposure DOUBLE PRECISION,
  drawdown DOUBLE PRECISION,
  PRIMARY KEY (account_id, ts)
);

CREATE TABLE risk_checked_orders (
  id UUID PRIMARY KEY,
  account_id TEXT NOT NULL,
  signal_id UUID,
  symbol TEXT NOT NULL,
  side TEXT NOT NULL,            -- BUY or SELL (long-exit only semantics)
  qty DOUBLE PRECISION NOT NULL,
  order_type TEXT,
  limit_price DOUBLE PRECISION,
  stop_loss DOUBLE PRECISION,
  take_profit DOUBLE PRECISION,
  limits_version INT NOT NULL,
  risk_checksum TEXT NOT NULL,  -- hash of limits snapshot + proposal fields
  expires_at TIMESTAMPTZ NOT NULL,
  created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE webhook_dedupe (
  alert_id TEXT PRIMARY KEY,
  received_at TIMESTAMPTZ NOT NULL,
  payload_hash TEXT
);

CREATE TABLE audit_events (
  id UUID PRIMARY KEY,
  ts TIMESTAMPTZ DEFAULT now(),
  actor TEXT,
  action TEXT,
  entity_type TEXT,
  entity_id TEXT,
  detail JSONB
);

CREATE TABLE model_promotions (
  model_name TEXT,
  version TEXT,
  stage TEXT,
  metrics JSONB,
  promoted_at TIMESTAMPTZ,
  promoted_by TEXT
);

CREATE TABLE experience_transitions (
  id BIGSERIAL PRIMARY KEY,
  ts TIMESTAMPTZ,
  symbol TEXT,
  obs JSONB,
  action JSONB,
  reward DOUBLE PRECISION,
  next_obs JSONB,
  done BOOLEAN,
  policy_version TEXT
);  -- for post-MVP online RL replay
```

**Idempotency:** `client_order_id` unique; Execution also stores short-TTL Redis key `idempotency:order:{client_order_id}`.

### Feature Groups

| Group | Examples | Horizon |
|-------|----------|---------|
| Price returns | log-return 1,5,20; realized vol | multi-TF |
| Trend | EMA20/50/200 distances, stack flags | multi-TF |
| Momentum | RSI14, MACD hist, ROC | multi-TF |
| Volatility | ATR14%, BB width, %B | multi-TF |
| Volume | OBV slope, volume z, VWAP dist | multi-TF |
| Regime | GMM label / soft probs | daily/hourly |
| Sentiment | rolling score (stub or FinBERT), intensity | rolling |
| Anomaly | AE error (optional) | bar |
| Portfolio (exogenous to per-symbol RL) | exposure, DD, cash frac, open positions | account |
| Calendar | session minute, DOW, earnings_blackout | — |

**Online key:** `feat:{symbol}:{feature_set}:{schema_version}` → JSON + ts.

---

## ML Pipeline

### Decision Path by Phase

```mermaid
flowchart TB
  X[Features + sequences optional] --> REG[Regime GMM]
  X --> SUP[LightGBM meta-label P_win|signal]
  X --> RULES[Confluence score A/B/C]
  REG --> GATE[MVP Gating]
  SUP --> GATE
  RULES --> GATE
  GATE --> CONF[Confidence = calibrated supervised]
  CONF --> RISK[Risk Engine sizes SL/TP]
  RISK --> OUT[Signal / HOLD]

  X --> RL[PPO MultiDiscrete shadow]
  RL -.->|if promoted & agrees| GATE
```

### Supervised Heads

| Phase | Model | Role |
|-------|-------|------|
| **MVP** | LightGBM **meta-labeler** on tabular multi-TF + sentiment aggregates | Calibrated **P(win \| confluence signal)** — not a free-running direction model |
| Later | LSTM/GRU/Transformer | Sequence dynamics / optional direction head |
| Later | XGBoost, TabNet | Ensemble diversity / interpretability |

### Meta-Labeling Semantics (MVP Normative)

LightGBM is a **meta-labeler** in the López de Prado sense, not a directional classifier on every bar.

| Rule | Spec |
|------|------|
| **Training sample set** | Only bars where confluence would emit **non-HOLD** (same A/B/C + HTF agree gates as live, using point-in-time features) |
| **Side for the sample** | The rules side at that bar (`BUY` or `SELL` long-exit intent) |
| **Label** | `1` if **triple-barrier success** for that side (touch TP before SL within vertical barrier); else `0` (SL hit or time expiry without TP) |
| **Model output** | Raw score → hold-out **isotonic/Platt** calibration → **`p_win = P(label=1 \| features, signal)`** |
| **Inference** | Run meta-model **only after** confluence proposes non-HOLD; if confluence is HOLD, do not use ML to invent a side |
| **Confidence definition** | `confidence` on a signal = calibrated `p_win` for that meta-labeled setup |

**BUY vs SELL (exit) use of confidence**

| Side | Gate on `p_win`? | Position sizing |
|------|------------------|-----------------|
| **BUY** (open/add long) | Yes — require `p_win ≥ MIN_CONF[regime]` (after any sentiment dampen) | Use calibrated `p_win` in fractional Kelly + vol-target path |
| **SELL** (reduce/close long only) | **No** ML confidence gate for exit eligibility once rules say SELL | **Ignore ML `p_win` for size** — exit fraction from rules/risk defaults (full close unless partial scale-out config) and optional RL `size_bin` if primary; no Kelly on exits |

Rationale: Kelly/vol-target of a reduction using “P(exit trade wins)” is ill-defined for MVP long-only risk; exits prioritize capital protection and rule discipline.

**Directional models (non-MVP):** If a future head predicts direction on every bar, require `sign(model_direction) == rules_side` else HOLD. **Not used in MVP** while meta-labeling is normative.

**Training discipline**

- Labels: **meta-label triple-barrier** with pinned ATR multiples (see Triple-Barrier & ATR Defaults)
- Validation: purged walk-forward + embargo (see Leakage Checklist)
- Calibration: hold-out isotonic/Platt on meta-label scores only  
- **Uncalibrated scores must not size BUY positions** (Risk Engine requires calibrated p for Kelly, else vol-target-only with 50% haircut)

### Triple-Barrier & ATR Defaults (`configs/defaults.yaml` contract)

Pinned for reproducibility of training labels, backtest brackets, and live Risk SL/TP. **Base timeframe = 15m.**

```yaml
# configs/defaults.yaml — barrier / stop section (normative MVP)
triple_barrier:
  base_timeframe: "15m"
  tb_pt_atr: 2.0          # profit-take barrier = entry ± 2.0 * ATR(14)
  tb_sl_atr: 1.0          # stop barrier = entry ∓ 1.0 * ATR(14)
  tb_max_bars: 26         # vertical barrier: 26 × 15m ≈ 6.5 exchange hours (~1 trading day)
  atr_period: 14
  # Label path uses same side as confluence: BUY barriers above/below entry;
  # SELL meta-labels use inverted barriers for long-exit “success” (favorable move down
  # is NOT used for short PnL — success = protective exit avoided adverse move / optional:
  # for SELL samples, success = price does not rise through SL-equivalent adverse barrier
  # before TP-equivalent favorable barrier within tb_max_bars — implement as long-exit R-multiple)

risk_stops:
  # Live/backtest initial SL/TP multiples of ATR(14); Risk Engine last writer
  # Default aligned to triple-barrier unless regime override:
  default_k_sl: 1.0       # = tb_sl_atr
  default_k_tp: 2.0       # = tb_pt_atr
  regime_k_sl_tp:
    trending_up:   { k_sl: 1.5, k_tp: 2.5 }
    trending_down: { k_sl: 1.5, k_tp: 2.0 }   # long-only: used if still holding into weakness
    ranging:       { k_sl: 1.0, k_tp: 1.5 }
    high_vol:      { k_sl: 2.0, k_tp: 2.0 }
    crisis:        { k_sl: 2.5, k_tp: 2.0 }   # widen SL; do not hunt large TP
```

**Parity rule (normative):** Backtest simulated SL/TP and meta-label barriers use the **same** ATR multiples (`tb_*` / regime `k_sl`/`k_tp`) unless a run is explicitly marked **cost/barrier stress-test** (e.g. 2× slippage or widened SL). Ship-gate metrics must use the non-stress default parity config.

### Unsupervised

- GMM/K-Means → regimes: `trending_up`, `trending_down`, `ranging`, `high_vol`, `crisis`
- Autoencoder optional post-MVP

### Multimodal Fusion

MVP: **tabular late fusion** (technical + sentiment aggregates + regime one-hot).  
Mid-fusion Transformers deferred.

### Ensemble / Gating Logic (MVP Normative)

```python
# packages/ml_core/gating.py — MVP
# Meta-labeler: p_win = P(triple-barrier success | confluence signal). NOT RL logits.
# Side always from rules. BUY gates/sizes on p_win; SELL exits ignore p_win for sizing.

REGIME_WEIGHTS = {
  "trending_up":   {"lgbm": 1.0},
  "trending_down": {"lgbm": 1.0},
  "ranging":       {"lgbm": 1.0},
  "high_vol":      {"lgbm": 1.0},
  "crisis":        {"lgbm": 1.0},
}

MIN_CONF = {  # applies to BUY meta-label confidence only
  "trending_up": 0.55, "trending_down": 0.55, "ranging": 0.62,
  "high_vol": 0.65, "crisis": 0.75,
}

def sentiment_conflict(side_sign: int, sent: float, sent_conf: float) -> bool:
    """True if strong sentiment opposes proposed side (mainly relevant for BUY)."""
    return sent_conf >= 0.6 and (side_sign * sent) < -0.25

def propose_signal(features, regime, lgbm, confluence, rl_policy=None, rl_mode="shadow"):
    side_rules, cscore = confluence.score(features)  # side in {+1,-1,0}, score [0,1]

    if cscore < 0.5 or side_rules == 0:
        return Hold("low_confluence")

    # Meta-model only after rules fire (training distribution match)
    p_win = lgbm.predict_calibrated(features.tabular)  # P(win|signal)
    conf = p_win
    side = side_rules  # +1 BUY, -1 SELL (long exit)

    if side > 0:  # BUY path
        if sentiment_conflict(side, features.sentiment, features.sentiment_conf):
            conf *= 0.5
        if conf < MIN_CONF[regime]:
            return Hold("low_confidence")
        use_ml_for_size = True
    else:  # SELL / long-exit path — no ML confidence gate; no Kelly on exit size
        use_ml_for_size = False
        conf = p_win  # still logged for analytics; Risk must not Kelly-size exits

    if rl_policy is not None:
        rl_side, rl_size_bin = rl_policy.act(features.rl_obs)
        log_shadow(rl_side, rl_size_bin)
        if rl_mode == "primary":
            if rl_side == 0:
                return Hold("rl_hold")
            if np.sign(rl_side) != np.sign(side):
                return Hold("rl_disagreement")
            features.rl_size_bin = rl_size_bin

    if features.get("anomaly", 0) > ANOMALY_BLOCK:
        return Hold("anomaly_block")

    return SignalProposal(
        side=side, confidence=conf, confluence=cscore, regime=regime,
        use_ml_for_size=use_ml_for_size,
    )
```

**Learned MoE weights / multi-model vote:** post-MVP when ≥2 production supervised heads exist.

**RL confidence:** PPO does not emit calibrated confidence; **never** use RL logits as p for Kelly.

**No MVP rules↔ML direction agreement gate:** side is rules-only; meta-labeler does not output an independent direction. If a directional head is added later, require `sign(model_direction) == rules_side` else HOLD.

### Model Registry & Promotion

- Log params, metrics, data hash, calibration ECE  
- Stages: Staging → Production  
- Supervised production requires walk-forward **minimum ship gates** + baselines  
- RL promotion requires beating supervised+confluence OOS on same folds + paper shadow ≥ soak  
- Rollback via `models:active` pointer  

### Online Learning

Post-MVP: nightly fine-tune with replay; no auto-promote.

### Inference SLOs (Profile-Based)

**Profile A — MVP ops (normative for SLOs):** 10–100 symbols, 15m bars, LightGBM + rules on CPU, sentiment async.

| Path | Target (p95) | Notes |
|------|--------------|-------|
| Online feature read | < 20 ms | Redis |
| Single-symbol LightGBM + confluence | < 50 ms | CPU |
| End-to-end signal API | < 200 ms | excl. broker |
| Webhook ACK | < 50 ms | async process after ACK |
| Bar ingest → feature update | < 2 s | no FinBERT wait |
| News → sentiment feature | < 30 s async | FinBERT batch OK |

**Profile B — later:** 500–2000 symbols batch at bar close; sequence models optional GPU.

**Assumptions:** ≤20 concurrent web users; WS fanout ≤50 connections; FinBERT never on synchronous bar path.

---

## RL Environment Design

### Framework & Scope

- **MVP algo:** **PPO only** (RLlib or Stable-Baselines3)  
- **MVP env:** **single-symbol** `TradingEnv` (Gymnasium)  
- Portfolio features are **exogenous context** (updated from account state, not multi-asset actions)  
- Portfolio construction = independent per-symbol proposals + **Risk Engine budget competition**  
- **Multi-asset RL / hierarchical RL / PPO+SAC ensemble voting: deferred (phase 2+)**

### Observation Space (Dict)

All floats `float32`, normalized with train-set stats frozen for eval.

```python
# packages/ml_core/rl_spaces.py
from gymnasium import spaces
import numpy as np

N_TECH = 32      # multi-TF indicators compact vector
N_SENT = 4       # score, conf, velocity, intensity
N_REGIME = 5     # soft probs or one-hot
N_PORT = 6       # cash_frac, dd, exposure, position_qty_sign, position_r, trades_today
N_SUP = 3        # p_win, p_up, expected_vol

OBS_SPACE = spaces.Dict({
    "tech":    spaces.Box(low=-10, high=10, shape=(N_TECH,), dtype=np.float32),
    "sent":    spaces.Box(low=-1, high=1, shape=(N_SENT,), dtype=np.float32),
    "regime":  spaces.Box(low=0, high=1, shape=(N_REGIME,), dtype=np.float32),
    "port":    spaces.Box(low=-10, high=10, shape=(N_PORT,), dtype=np.float32),
    "sup":     spaces.Box(low=0, high=1, shape=(N_SUP,), dtype=np.float32),
})
```

| Key | Contents |
|-----|----------|
| `tech` | EMA distances, RSI/100, ATR%, MACD hist z, BB %B, SuperTrend dir, VWAP dist, OBV slope, multi-TF packed |
| `sent` | sentiment score/conf/velocity/intensity |
| `regime` | GMM soft probabilities |
| `port` | exogenous account context for current symbol position + portfolio DD/exposure |
| `sup` | calibrated supervised outputs as priors |

### Action Space (MVP — MultiDiscrete PPO)

**Chosen option (A):** MultiDiscrete — side × size bins. No hybrid continuous head in MVP.

```python
# side: 0=HOLD, 1=BUY, 2=SELL (SELL = reduce/close long only; if flat, SELL→no-op)
# size_bin: 0..4 → fraction of risk-allowed notional {0.0, 0.25, 0.5, 0.75, 1.0}
# size_bin ignored when side==HOLD; BUY uses bin; SELL uses bin as exit fraction (1.0 = full close)

ACTION_SPACE = spaces.MultiDiscrete([3, 5])  # shape (2,), dtype int64

SIZE_BIN_TO_FRAC = np.array([0.0, 0.25, 0.5, 0.75, 1.0], dtype=np.float32)
```

**Optional later (not MVP):** SAC continuous `position_delta ∈ [-1, 1]` with long-only clamp; or hierarchical discrete + offline size head.  
**Deferred:** multi-algorithm ensemble vote/average (different normalizers, disagreement protocol) — requires explicit Aggregation API PR.

**Stop/TP ATR mults:** not in RL action MVP; Risk Engine sets SL/TP from ATR and regime tables.

### Reward Function (Operational MVP)

**Scope:** per-step reward on **single-symbol** mark-to-market contribution, with portfolio DD terms from exogenous account equity curve.

\[
r_t = (R_t - r_f \cdot \Delta t) - \lambda_{vol}\,\hat\sigma_t - \lambda_{cost}\,c_t - \lambda_{dd}\,\max(0,\, DD_t - DD_{soft})^2
\]

| Symbol | Definition | Default |
|--------|------------|---------|
| \(R_t\) | Symbol contribution to portfolio simple return over step (15m bar) | — |
| \(r_f \cdot \Delta t\) | Risk-free prorated to step | FRED daily / steps_per_day |
| \(\hat\sigma_t\) | Realized vol of symbol returns over last **20 steps** (std) | — |
| \(c_t\) | Fees + slippage model charged on trades this step | — |
| \(DD_t\) | Account drawdown from peak equity ∈ [0,1] | — |
| \(DD_{soft}\) | Soft DD threshold | **0.10** |
| \(\lambda_{vol}\) | | **0.10** |
| \(\lambda_{cost}\) | | **1.0** (costs already in currency return units; scale so typical \|r\| ~ 1e-3…1e-2) |
| \(\lambda_{dd}\) | | **5.0** |

**Reward scaling:** clip \(r_t\) to **[-1, 1]** after computation for PPO stability; log unclipped for diagnostics.

**Hard terminate episode if** \(DD_t \ge DD_{hard}\) (**0.15**).

**Unit test requirements:** synthetic flat path → near-zero mean reward; random churn → negative mean from costs; reward finite, no NaN.

#### Deferred phase-2 terms (exact formulas; not in MVP training)

**SortinoBonus** (optional \(\lambda_4 = 0.05\)):

\[
\text{SortinoBonus}_t = \mathrm{clip}\big(\mathrm{Sortino}_{w}(t) - \mathrm{Sortino}_{w}(t-1),\, -0.1,\, 0.1\big)
\]

where Sortino uses window \(w=20\) steps, downside deviation vs 0.

**SentimentAlign** (optional \(\lambda_5 = 0.02\)):

\[
\text{SentimentAlign}_t =
\begin{cases}
+\lambda_5 \cdot |s_t| & \text{if } \mathrm{sign}(\text{action}_t)=\mathrm{sign}(s_t),\, |s_t|>0.3,\, c^{sent}_t>0.6 \\
-\lambda_5 \cdot |s_t| & \text{if opposite and same strength} \\
0 & \text{otherwise}
\end{cases}
\]

### Episode Design

- Step = base TF bar close (**15m**)  
- Episode = random contiguous windows within train folds  
- Transaction model: fee schedule + slippage ∝ ATR × size  
- Long-only: BUY opens/adds (capped); SELL reduces; no negative inventory  

### Training Stability

- Obs normalization frozen for eval  
- Domain randomization of costs ±20%  
- Evaluate only on unseen time folds  
- Ablation plan: remove \(\lambda_{dd}\), remove \(\lambda_{vol}\), costs-only—log Sharpe/DD deltas  

---

## Risk Management Module

Risk is a **hard control plane**. Execution **must reject** any order lacking a valid, unexpired `RiskCheckedOrder`.

### RiskCheckedOrder Contract

```python
class RiskCheckedOrder(BaseModel):
    id: UUID
    account_id: str
    signal_id: UUID | None
    symbol: str
    side: Literal["BUY", "SELL"]      # SELL = long reduce/close only
    qty: float                        # shares; final after all caps
    order_type: Literal["market", "limit"]
    limit_price: float | None
    stop_loss: float | None           # absolute price; Risk is last writer
    take_profit: float | None
    limits_version: int               # from risk_limits row
    risk_checksum: str                # sha256(limits_json + sized_fields)
    execution_mode: Literal["PAPER", "LIVE"]
    expires_at: datetime              # e.g. now + 60s
```

**Invariants**

1. Execution Service verifies: row exists, not expired, checksum matches recomputation, kill switch not engaged, `execution_mode` matches account.  
2. No broker submit without this record.  
3. **Risk Engine is last writer** of `qty`, `stop_loss`, `take_profit`.  
4. Long-only: if `side==SELL` and position qty ≤ 0 → reject; SELL qty ≤ position qty.

### Position Sizing

**BUY (open/add):**

1. Vol-target: \( q = \frac{\text{target\_vol}\cdot\text{equity}}{\hat\sigma\cdot\text{price}} \)  
2. Fractional Kelly only if `use_ml_for_size` and confidence is **calibrated meta-label `p_win`**:  
   \( f = \kappa \frac{p b - (1-p)}{b} \), \(\kappa=0.25\) default, \(p=\) calibrated P(win\|signal), \(b=\) TP/SL = `k_tp/k_sl`  
3. If uncalibrated → **vol-target only** with 50% haircut  
4. Final size = min(vol-target, Kelly, per-symbol max, heat remaining, RL size_bin hint if any)

**SELL (long-exit):**

1. **Do not** apply Kelly or meta-label `p_win` to size  
2. Default: **close 100%** of position (or config partial ladder, e.g. 50%/50%)  
3. Optional: RL `size_bin` as exit fraction when `ff_rl_policy=primary`  
4. Cap: SELL qty ≤ position qty; reject if flat  

### Stops & Targets

| Responsibility | MVP default |
|----------------|-------------|
| Initial SL/TP prices | **Risk Engine** from regime `k_sl`/`k_tp` × ATR(14); see Triple-Barrier & ATR Defaults |
| Label ↔ live parity | Same ATR multiples as `tb_sl_atr` / `tb_pt_atr` unless stress-test run |
| Broker placement | Prefer **broker bracket** (Alpaca) when available; else software monitor loop |
| Software monitor | Always running as backup; reconciles broker SL if rejected |
| Time stop | Align with vertical barrier: **`tb_max_bars=26`** on 15m (exit if thesis not validated) |
| Trailing | Optional after +1R |

**Regime `k_sl` / `k_tp` table (normative)**

| Regime | `k_sl` | `k_tp` |
|--------|--------|--------|
| `trending_up` | 1.5 | 2.5 |
| `trending_down` | 1.5 | 2.0 |
| `ranging` | 1.0 | 1.5 |
| `high_vol` | 2.0 | 2.0 |
| `crisis` | 2.5 | 2.0 |
| fallback / label default | **1.0** (`tb_sl_atr`) | **2.0** (`tb_pt_atr`) |

Spike Alpaca bracket support before live PR.

### Portfolio Limits (defaults)

| Limit | Default |
|-------|---------|
| Max position % equity | 5% |
| Max gross exposure | 100% long-only |
| Max sector exposure | 25% (needs `instruments.sector`) |
| Max daily loss | 2% → halt new entries |
| Max DD soft / hard | 10% / 15% |
| Max open positions | 10 |
| Max trades/day | 20 |

### Kill Switches (defaults)

| Mode | Behavior |
|------|----------|
| Engage | Cancel open **entry** orders; **block new** RiskCheckedOrders; alert |
| **Auto-flatten** | **OFF** by default (`auto_flatten_on_halt=false`) — safer ops; human decides flatten |
| Live hard DD | Engage kill; still no auto-flatten unless flag true |
| Data stale / broker desync / model health | Engage kill |

### Risk Event Logging

All rejects/breaches → `audit_events` + metrics.

---

## Signal Engine — Confluence & Confidence

### Default Timeframe Stack

| Name | Timeframe | Weight \(w_{tf}\) |
|------|-----------|-------------------|
| HTF | **1d** | 0.45 |
| ITF | **1h** | 0.35 |
| LTF | **15m** | 0.20 |

Config: `configs/defaults.yaml` → also generates Pine input docs.

### Indicator Parameter Defaults (single source of truth)

| Indicator | Params |
|-----------|--------|
| EMA | 20, 50, 200 |
| RSI | 14 |
| ATR | 14 |
| VWAP | session |
| SuperTrend | ATR 10, multiplier **3.0** |
| MACD | **12, 26, 9** |
| Bollinger | **20, 2.0** σ |
| ADX | **14** |
| OBV | standard cumulative |

### Setup Scoring Rules

Each setup returns `side ∈ {+1, -1, 0}` and `score ∈ [0,1]` per timeframe.

#### Setup A — Trend / Momentum / Volatility (EMA + RSI + ATR)

**BUY (+1)** if all:

1. `EMA20 > EMA50 > EMA200`  
2. `close > EMA20`  
3. `40 ≤ RSI14 ≤ 65`  
4. `ATR% = ATR14/close` within `[0.005, 0.05]` (tradable vol band; tune per universe)

**SELL (−1)** (long exit signal) if all:

1. `EMA20 < EMA50` or `close < EMA50`  
2. `RSI14 ≥ 60` declining or `RSI14 > 70`  
3. ATR% band OK (avoid dead markets)

**Else** side=0, score=0.

**Score:** 1.0 if all conditions; partial credit 0.5 if stack aligned but RSI outside band by ≤5 points; else 0.

#### Setup B — Intraday / Institutional (VWAP + SuperTrend + OBV)

**BUY** if:

1. `close > VWAP` and reclaim (prior bar ≤ VWAP or within 0.1% )  
2. SuperTrend direction **up**  
3. OBV slope > 0 over 10 bars **or** volume z-score > 0  

**SELL** if opposite (close < VWAP, SuperTrend down, OBV slope < 0).

**Score:** 1.0 full agreement; 0.66 if 2 of 3; 0 if <2.

#### Setup C — Momentum Expansion (MACD + BB + ADX)

Defaults: **MACD(12,26,9), BB(20,2), ADX(14)**.

**BUY** if:

1. MACD line > signal and histogram > 0 (or hist rising 2 bars)  
2. `%B > 0.5` or price riding upper band without RSI extreme conflict  
3. **ADX(14) ≥ 20** (trend strength; filters dead markets)

**SELL** if MACD hist < 0 and line < signal, `%B < 0.5`, ADX ≥ 20.

**Score:** average of {macd_ok, bb_ok, adx_ok} as 0/1 components.

### Multi-Timeframe Aggregation

```
setup_side[s] = sign from HTF setup if non-zero else ITF else LTF  # HTF priority for side
setup_score[s] = w_htf*score_htf + w_itf*score_itf + w_ltf*score_ltf

# Agreement: boolean agree_htf[s] = setup_side on HTF non-zero and matches proposed side
confluence_raw = 0.4*setup_score[A] + 0.3*setup_score[B] + 0.3*setup_score[C]
# sentiment component
confluence_raw += 0.15 * clip(sentiment_score * side, 0, 1) * sentiment_conf
# ml component  
confluence_raw += 0.20 * conf_supervised   # already [0,1]
# conflict penalty
if setup sides disagree across A/B/C on HTF: confluence_raw -= 0.25

confluence_score = clip(confluence_raw, 0, 1)
```

**Emit trade only if:**

1. `confluence_score ≥ 0.5`  
2. **At least 2 of 3 setups** have HTF `side` equal to proposed side (non-zero)  
3. **BUY only:** calibrated meta-label `p_win` ≥ `MIN_CONF[regime]` (after sentiment dampen if any)  
4. **SELL (exit):** rules/confluence sufficient — **no** `MIN_CONF` on meta-label `p_win`  
5. Risk budget available (BUY); position exists (SELL); not earnings blackout; anomaly gate pass  

**Agree definition:** HTF setup `side == proposed side` and `score > 0`.

### Signal Payload

```json
{
  "symbol": "AAPL",
  "ts": "2026-07-19T15:30:00Z",
  "side": "BUY",
  "confidence": 0.81,
  "size_pct_equity": 0.04,
  "entry_ref": 228.5,
  "stop_loss": 224.1,
  "take_profit": 236.8,
  "regime": "trending_up",
  "confluence": {
    "setup_a": 0.9,
    "setup_b": 0.7,
    "setup_c": 0.8,
    "sentiment": 0.65,
    "ml_ensemble": 0.78,
    "htf_agree_count": 3
  },
  "model_versions": {"lgbm": "1.0.0", "rl": "shadow-ppo-3"},
  "rationale": "HTF EMA stack bullish; RSI 55; VWAP reclaim; ADX 24; calibrated p_win 0.81"
}
```

---

## TradingView Integration

### Pine Script

- `pine/elitequant_confluence_strategy.pine`  
- Inputs **must match** `configs/defaults.yaml` (generated comment block in Pine)  
- Alerts use `alert()` JSON **without secrets**

**Alert JSON schema (no secret field)**

```json
{
  "alert_id": "{{strategy.order.id}}-{{timenow}}",
  "symbol": "{{ticker}}",
  "exchange": "{{exchange}}",
  "side": "BUY",
  "price": "{{close}}",
  "tf": "{{interval}}",
  "strategy": "confluence_v1",
  "ts": "{{timenow}}"
}
```

### Webhook Auth (HMAC only)

| Item | Spec |
|------|------|
| Header | `X-EliteQuant-Signature: sha256=<hex>` |
| Payload | raw body bytes |
| Algorithm | `HMAC-SHA256(secret, body)` |
| Timestamp header | `X-EliteQuant-Timestamp: <unix_ms>` |
| Max skew | **5 minutes** |
| Dedupe | `alert_id` in `webhook_dedupe` / Redis TTL **24h** |
| Rate limit | e.g. 60 req/min per secret |
| On failure | 401/429; metric `webhook_auth_failures_total` |
| **Never** | shared secret inside JSON body or query string |

TradingView may send custom headers via alert webhook configuration where supported; if platform limitations prevent custom HMAC headers, use a **path-token** URL (`/webhooks/tradingview/{url_token}`) that is rotated and not logged in full—still **not** a body secret. Validate during **vendor spike** before PR-19.

### Modes

| Mode | Behavior | Default |
|------|----------|---------|
| **shadow** | Log only | dev |
| **tv_primary** | TV → risk → exec (ML optional filter) | **paper only** |
| **confirm** | TV alert must agree with native signal within **15 minutes** | **live default** |

### Sequence

```mermaid
sequenceDiagram
  participant TV as TradingView
  participant WH as Webhook Ingress
  participant SIG as Signal
  participant RISK as Risk
  participant EX as Execution
  participant BR as Broker

  TV->>WH: POST body + HMAC headers
  WH->>WH: Verify HMAC, skew, dedupe
  WH-->>TV: 202 Accepted
  WH->>SIG: SignalIntent(source=tradingview)
  alt live confirm mode
    SIG->>SIG: Require native agreement window
  end
  SIG->>RISK: Proposal
  RISK->>EX: RiskCheckedOrder or Reject
  EX->>EX: Verify RiskCheckedOrder
  EX->>BR: Place order
```

### Pine ↔ Python Parity

- Shared CSV golden fixtures under `packages/indicators/tests/fixtures/`  
- PR-05/PR-19 acceptance: closed-bar outputs within **epsilon** (e.g. 1e-6 rel or 1e-4 abs for prices)  
- Document warmup bars for SuperTrend/MACD/ADX  

---

## Backtesting Engine

### Requirements

- Event-driven over bars (+ optional news by `ingested_at`)  
- Walk-forward folds  
- Costs + slippage  
- Shared decision kernel with live  
- Metrics + **baselines** + bootstrap CIs  

### Anti-Overfitting Controls

- Purged CV / embargo (Leakage Checklist)  
- Limited hyperparam search; nested validation  
- Train→test degradation report  
- Cost stress 2× slippage  
- Minimum trade count thresholds (below)  

### Output Artifacts (mandatory for promotion)

- Equity curve, DD, blotter  
- Per-regime breakdown  
- Bootstrap CI on Sharpe (e.g. 1000 resamples)  
- Baseline comparison table  
- Cost-stress table  

### Baselines (required comparison)

1. Buy-and-hold SPY (or equal-weight universe)  
2. Simple EMA(20/50) cross long-only with same costs  
3. Rules-only confluence (no ML)  

---

## Paper Trading & Live Execution

### Broker Adapters

```python
class BrokerAdapter(Protocol):
    async def submit_order(self, order: RiskCheckedOrder) -> OrderAck: ...
    async def cancel_order(self, broker_order_id: str) -> None: ...
    async def list_positions(self) -> list[Position]: ...
    async def list_open_orders(self) -> list[Order]: ...
    async def get_account(self) -> AccountState: ...
```

Execution rejects if argument is not a validated `RiskCheckedOrder`.

### Execution Sequence

```mermaid
sequenceDiagram
  participant SIG as Signal
  participant RISK as Risk
  participant EX as Execution
  participant BR as Broker API
  participant DB as Postgres

  SIG->>RISK: SignalProposal
  RISK->>RISK: Size, SL/TP, limits, halt
  alt Rejected
    RISK-->>SIG: RiskReject
  else Approved
    RISK->>DB: insert RiskCheckedOrder
    RISK->>EX: RiskCheckedOrder
    EX->>EX: verify checksum/expiry/mode
    EX->>BR: submit (+ bracket if supported)
    BR-->>EX: fills
    EX->>DB: orders + fills + positions
  end
```

### Paper vs Live

- Same code path; `execution_mode` on account and orders  
- **Paper soak hard gate (normative):** Minimum of **60 trading days** of paper trading **and** ≥**100** closed paper trades. If 60 trading days elapse with fewer than 100 closed trades, **continue paper** until 100 are reached. **90 calendar days** is a soft planning estimate only — **not** an early exit that can undercut the 60 trading-day minimum. Required before `ff_live_trading`.  
- Live: flags + checklist + confirm-mode default for TV  

### Paper Soak Exit Criteria (hard)

All required:

1. **≥60 trading days** of paper **and** **≥100** closed paper trades (see wording above; no calendar shortcut)  
2. No unresolved critical incidents (desync, unauthorized orders)  
3. OOS/paper metrics meet **minimum ship gates** (not necessarily aspirational targets)  
4. Risk limits tested (halt drill documented)  
5. Backup/restore of Postgres verified once  
6. Sign-off: `risk_admin` + `owner` in audit log  

### Reconciliation

Cron every 5m: broker vs ledger; drift → halt + alert.

---

## Web App UX

1. Dashboard — equity, PnL, regime, kill-switch  
2. Charts — markers, SL/TP  
3. Signals — feed + confluence drawer  
4. Portfolio — positions, orders, fills  
5. Risk Console — limits CRUD, halt (role-gated)  
6. Research/Backtest — runs + baselines  
7. Settings — broker connect, webhook mode, mode toggle PAPER/LIVE  
8. Audit — lineage  

Disclaimers on every trading view: **Not financial advice.**

---

## Security & Privacy Considerations

| Threat | Mitigation |
|--------|------------|
| Stolen broker keys | Secrets manager, scoped keys, rotation |
| Webhook forgery | HMAC header, skew, dedupe, rate limit |
| Account takeover | Auth.js, MFA when available, RBAC |
| Log exfil | Redact secrets |
| Bad data | QA gates, versioned datasets |

**Roles:** `viewer`, `trader`, `risk_admin`, `ml_admin`, `owner`

**Compliance:** Not financial advice; user responsibility for PDT/tax/jurisdiction; encrypt PII; audit orders/signals.

---

## Observability

### Metrics

- `ingestion_lag_seconds`, `feature_freshness_seconds`  
- `signal_inference_ms`, `signals_emitted_total{side,regime}`  
- `risk_rejects_total{reason}`, `orders_submitted_total{mode}`  
- `portfolio_drawdown`, `webhook_auth_failures_total`  
- `kill_switch_engaged`  

### Operational Runbooks (outline — required before live)

| Failure mode | Detection | Immediate action | Follow-up |
|--------------|-----------|------------------|-----------|
| **Kill switch / halt** | metric + UI | Confirm cancel entries; decide flatten manually | RCA; clear halt only after green checks |
| **Data stale** | `feature_freshness` > 2× bar period | Halt new entries | Fix ingest; backfill; resume |
| **Broker desync** | reconciler diff | Halt; do not trade | Reconcile fills; manual adjust ledger |
| **Signal service down** | health fail | Open orders: **leave brackets**; no new signals | Restart; verify no duplicate client_order_ids |
| **Repeated order rejects** | reject rate | Halt | Check buying power, symbols, risk checksum bugs |

### DR / Backup (from paper onward)

| Item | Default |
|------|---------|
| Postgres backup | Daily logical dump + WAL if available |
| RPO | ≤ 24h for paper; ≤ 1h target for live |
| RTO | ≤ 4h restore to paper-capable state |
| MinIO/models | Versioned artifacts; registry pointer rollback |

---

## Rollout Plan

### Feature Flags

- `ff_ingestion_polygon`, `ff_signal_ml`, `ff_rl_policy` (shadow|primary|off)  
- `ff_tradingview_webhooks`, `ff_paper_trading`, `ff_live_trading` (**default off**)  
- `ff_finbert`, `ff_online_learning`  

### Stages

1. Research backtests  
2. Paper alpha  
3. **Paper soak gate (hard)**  
4. Limited live  
5. Scale (optional K8s)  

### Rollback

Model pointer, disable live flag, halt, Helm/Compose revision.

---

## Performance Targets & Success Metrics

### System SLOs

See **Inference SLOs (Profile A)** above. Availability target 99.5% MVP / 99.9% later.

### Aspirational Evaluation Targets (research, not ship gates)

| Metric | Aspirational |
|--------|----------------|
| Sharpe (walk-forward OOS) | > 1.8 |
| Profit Factor | > 2.5 |
| Annualized return | > 25% |
| Max drawdown | < 18% |

These are **evaluation goals** for research dashboards. They are **not** required to enable paper trading. Live profitability is never guaranteed.

### Minimum Ship Gates (normative)

Must pass **simultaneously** on the **same** walk-forward OOS config:

| Gate | Requirement |
|------|-------------|
| Universe / period | Documented (default top 100 ADV; ≥3 years history preferred; costs: commission + 2 bps slip min) |
| Baseline Sharpe | Strategy OOS Sharpe **>** buy-and-hold **and** **>** EMA cross baseline |
| MaxDD | OOS MaxDD **< 25%** (looser than aspirational 18%) |
| Profit factor | OOS PF **> 1.2** |
| Degradation | Train Sharpe − Test Sharpe **< 0.8** (flag if larger; block if > 1.2) |
| Trade count | ≥ **200** OOS trades (or ≥100 if universe tiny—document) |
| Cost stress | Still PF > 1.0 at 2× slippage |
| Artifacts | Bootstrap CI, blotter, baselines table stored |

**Paper promote to live:** paper soak criteria + paper metrics not worse than OOS ship gates by agreed band (e.g. Sharpe within 0.5 of OOS).

**All four aspirational metrics simultaneous** is **not** a ship requirement.

---

## Realistic Risk Callouts

| Risk | Severity | Mitigation |
|------|----------|------------|
| Backtest overfitting | High | Ship gates, baselines, soak, cost stress |
| Look-ahead bias | High | Leakage checklist + tests |
| Survivorship | Medium | Point-in-time universe when data allows |
| Data vendor gaps | High | QA, freshness halt |
| Regime shift | High | Crisis MIN_CONF, kill switch |
| RL instability | Medium | Shadow until beat baseline; risk hard gate |
| Platform complexity | High | Complexity budget; modular monolith |
| Security of keys | High | Secrets manager |
| Regulatory | High | Disclaimers |

Historical performance ≠ future results.

---

## Alternatives Considered

### 1. Monolithic Jupyter-to-prod scripts

Reject for production; allow under `/research`.

### 2. Pure supervised without rules confluence

Weaker explainability and regime gates; **reject as sole path**—use both.

### 3. Fully autonomous LLM agent trading

Non-deterministic, hard to backtest; LLM for explain/summary only.

### 4. Kafka/Redpanda vs Redis Streams vs cron

MVP: Redis Streams or in-process; Redpanda when multi-consumer durability required.

### 5. Feast vs custom feature store

Custom dual-write MVP.

### 6. Vectorized library (vectorbt / backtrader / zipline) vs custom engine

- **Pros of library:** speed to first equity curve  
- **Cons:** train/serve skew vs live decision kernel; harder to share risk path  
- **Decision:** thin custom event-driven engine **reusing** live kernel; optional vectorbt for research only  

### 7. Managed ML (SageMaker/Vertex) vs self-host MLflow/Ray

- **Pros managed:** less ops  
- **Cons:** cost, lock-in, greenfield overkill  
- **Decision:** self-host MLflow local/Compose MVP; managed later if scale demands  

### 8. Many microservices vs modular monolith

- **Pros microservices:** independent scale  
- **Cons:** distributed complexity before product-market fit  
- **Decision:** **modular monolith until paper works**  

### 9. Rules-only confluence MVP without ML

- **Pros:** fastest path, fully explainable, good baseline  
- **Cons:** leaves calibrated confidence/Kelly weaker  
- **Decision:** **rules+LightGBM is MVP**; rules-only is baseline and emergency fallback flag  

### 10. IBKR first vs Alpaca

- **IBKR:** deeper markets, heavier ops (Gateway)  
- **Alpaca:** paper UX, simpler API  
- **Decision:** Alpaca first; IBKR adapter later  

### 11. RL-primary from day one vs supervised+rules primary

- RL often unstable on noisy equities early  
- **Decision:** supervised+confluence primary; RL shadow until OOS win (see Key Decision #6)  

---

## Key Decisions

| # | Decision | Rationale |
|---|----------|-----------|
| 1 | **Monorepo** + shared kernel | Train/serve skew control |
| 2 | **FastAPI modular monolith + Next.js** | Speed + clear later split |
| 3 | **Postgres/Timescale + Redis + MinIO**; queue flexible | Enough for MVP without Kafka tax |
| 4 | **Polygon primary** | Production data quality |
| 5 | **Configured regime weights; late fusion** | Operable; learned MoE later |
| 6 | **Supervised+confluence primary; RL optional primary after OOS win** | RL value unproven until beat baseline; risk already multi-objective |
| 6b | **MVP LightGBM = meta-labeler P(win\|signal); BUY sizes on p_win; SELL exits ignore ML for size** | Avoids directional/every-bar ambiguity; Kelly only on entries |
| 7 | **Risk Engine hard control + RiskCheckedOrder** | Capital safety; execution invariant |
| 8 | **Shared decision kernel backtest/paper/live** | Honest evaluation |
| 9 | **Triple-barrier + purged walk-forward + leakage** | Leakage control |
| 10 | **MVP RL: PPO MultiDiscrete [side×size_bin]; single-symbol** | Implementable; defer hybrid/ensemble |
| 11 | **Alpaca first** | Fast paper path |
| 12 | **TV first-class; HMAC-only; live confirm-mode default** | Security + dual confirmation |
| 13 | **Feature flags; live default off; paper soak ≥60 trading days AND ≥100 trades** | Safe rollout; no calendar early-exit |
| 14 | **MLflow staged promotion** | No unvetted prod models |
| 15 | **Setup C = MACD(12,26,9)+BB(20,2)+ADX(14)** | Non-redundant third leg |
| 16 | **Long-only; SELL=long exit** | Simpler MVP |
| 17 | **Compose → K8s only when needed** | Complexity budget |
| 18 | **Disclaimers; aspirational ≠ ship gates** | Legal/ethical clarity |
| 19 | **Sentiment stub first; FinBERT async optional** | Unblock data path |
| 20 | **Single-operator Auth.js defaults** | Unblock PR-01/02 |

---

## Open Questions

Still open for product override; **defaults above apply until answered**:

1. Exact universe / liquidity filters beyond top 100?  
2. Shorting and leverage timeline?  
3. Polygon budget tier?  
4. GPU budget for FinBERT/sequence?  
5. Multi-tenant SaaS later?  
6. Public signup geo restrictions?  
7. Production cloud confirmation (AWS default assumption)?  
8. ~~TV confirm for live?~~ **Resolved default: confirm mode for live** — revisit only with written exception  

---

## API / Interface Changes

OpenAPI is source of truth after implementation; MVP surface:

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/v1/health` | Liveness |
| POST | `/api/v1/auth/login` | Session (Auth.js may own routes) |
| POST | `/api/v1/auth/logout` | Logout |
| GET | `/api/v1/me` | User + role |
| GET | `/api/v1/signals` | List/filter (pagination: `cursor`, `limit`) |
| GET | `/api/v1/signals/{id}` | Detail |
| GET | `/api/v1/portfolio` | Equity, positions summary |
| GET | `/api/v1/positions` | Positions |
| GET | `/api/v1/orders` | Orders (`execution_mode` filter) |
| GET | `/api/v1/fills` | Fills |
| POST | `/api/v1/positions/flatten` | Manual flatten (role-gated) |
| GET/PUT | `/api/v1/risk/limits` | Risk limits CRUD |
| POST | `/api/v1/risk/halt` | Engage kill switch |
| DELETE | `/api/v1/risk/halt` | Clear halt |
| GET | `/api/v1/risk/halt` | Halt status |
| POST | `/api/v1/brokers/connect` | Store broker keys server-side |
| GET | `/api/v1/brokers/status` | Connection/health |
| POST | `/api/v1/account/mode` | PAPER/LIVE toggle (gated) |
| GET/PATCH | `/api/v1/flags` | Feature flags admin |
| POST | `/api/v1/backtests` | Launch job |
| GET | `/api/v1/backtests/{id}` | Status + metrics |
| GET | `/api/v1/models` | List registry |
| POST | `/api/v1/models/promote` | Promote |
| POST | `/api/v1/models/rollback` | Rollback active |
| GET/PUT | `/api/v1/webhooks/tradingview/config` | Mode shadow/confirm/tv_primary |
| POST | `/webhooks/tradingview` | HMAC webhook |
| WS | `/ws/v1/stream` | Signals, orders, portfolio |

**Error model:** `{ "error": { "code": "RISK_REJECT", "message": "...", "details": {} } }` with HTTP 4xx/5xx.  
**Pagination:** cursor-based for lists.

---

## Data Model Changes

Greenfield — schema as above. Alembic migrations. Timescale compression/retention in migration or ops script.

---

## Phased Delivery Strategy

| Phase | Name | Outcome | MVP? |
|-------|------|---------|------|
| 0 | Scaffold | Compose, contracts, monolith shell | Yes |
| 1 | Data | Bars, CA, QA, universe | Yes |
| 2 | Features | Indicators, feature API, sentiment stub | Yes |
| 3 | Rules + LightGBM | Confluence + calibrated model | Yes |
| 4 | Risk + Signal | RiskCheckedOrder path | Yes |
| 5 | Backtest + baselines | Walk-forward reports | Yes |
| 6 | Paper exec + thin UI | Alpaca paper E2E | Yes (**MVP cut**) |
| 7 | Soak gate | 60d checklist | Yes before live |
| 8 | RL shadow | PPO MultiDiscrete | Later |
| 9 | Full web charts / TV | UX + webhooks | Later / parallel |
| 10 | FinBERT / sequence / RL primary | Upgrades | Later |
| 11 | Live | After soak | Later |
| 12 | K8s harden | Scale | Later |

---

## References

- López de Prado — *Advances in Financial Machine Learning*  
- Gymnasium / Ray RLlib / SB3 PPO docs  
- MLflow Model Registry  
- TimescaleDB hypertables & compression  
- Alpaca API (brackets spike required)  
- TradingView Pine v5 alerts  
- OpenTelemetry (optional post-MVP)  

---

## PR Plan

Effort: **S** <1–2d, **M** ~3–5d, **L** >1w. **MVP** = required for vertical paper slice.

### PR-01: Monorepo scaffold & Compose baseline — **S / MVP**

- **Files:** workspace, `packages/common`, `packages/contracts`, `configs/defaults.yaml`, `docker-compose.yml` (Postgres+Timescale, Redis, MinIO), CI, README  
- **Deps:** none  
- **Description:** Layout, lint/test, healthful empty FastAPI monolith, no business logic.

### PR-02: Domain contracts, schema, Auth shell — **M / MVP**

- **Files:** Pydantic contracts (`RiskCheckedOrder`, signals, FeatureSchemaV1), Alembic (users, accounts, instruments+sector, bars, news, signals, orders, fills, risk_limits, kill_switch, risk_checked_orders, webhook_dedupe, audit_events), Auth.js stub  
- **Deps:** PR-01  
- **Description:** Full MVP schema + `/health` + `/api/v1/me` stub.

### PR-03: Market data ingestion + universe + corporate actions — **M / MVP**

- **Files:** ingestion module, Polygon/Alpaca adapters, CA table/adjust, universe seed top-N ADV, QA metrics  
- **Deps:** PR-02  
- **Description:** Historical backfill + incremental bars; **vendor spike notes** in PR description.  
- **Note:** Yahoo research-only.

### PR-04: News ingestion + sentiment **stub** — **S / MVP**

- **Files:** news worker, `published_at`/`ingested_at`, keyword/VADER polarity stub  
- **Deps:** PR-02  
- **Description:** No FinBERT required. FinBERT = separate later PR.

### PR-04b: FinBERT async sentiment (optional) — **M / Later**

- **Deps:** PR-04  
- **Description:** Batch GPU/CPU FinBERT; never block bar features. Flag `ff_finbert`.

### PR-05: Indicators library + golden fixtures — **M / MVP**

- **Files:** `packages/indicators`, fixtures CSV, parity epsilon tests, params from `configs/defaults.yaml`  
- **Deps:** PR-01  
- **Description:** EMA/RSI/ATR/VWAP/SuperTrend/MACD/BB/ADX/OBV.

### PR-06: Feature service online/offline — **M / MVP**

- **Files:** feature module, Redis keys with schema_version, Parquet writers, leakage unit tests (HTF completed bars)  
- **Deps:** PR-03, PR-04, PR-05  
- **Description:** Multi-TF features; point-in-time joins.

### PR-07: Regime GMM (+ optional AE research) — **S / MVP (GMM only)**

- **Files:** `ml_core/regime.py`, train script under `research/` or `rl_train/scripts`, MLflow log  
- **Deps:** PR-06  
- **Description:** Regime labels into features. AE deferred if timeboxed.

### PR-08a: LightGBM meta-labeler + triple-barrier + calibration — **M / MVP**

- **Files:** meta-label sample builder (confluence non-HOLD only), triple-barrier with `tb_pt_atr=2.0`/`tb_sl_atr=1.0`/`tb_max_bars=26`, purged WF, LightGBM train, isotonic calibration, MLflow  
- **Deps:** PR-06, PR-07, confluence scoring available (can share pure functions with PR-10 or land rules lib earlier)  
- **Description:** **Meta-labeler only** — P(win\|signal); not every-bar direction. Ship-gate metrics helpers.

### PR-08b: Sequence models (LSTM/Transformer) — **L / Later**

- **Deps:** PR-08a  
- **Description:** Optional ensemble head.

### PR-08c: TabNet / XGBoost extras — **M / Later**

- **Deps:** PR-08a  

### PR-09: Risk engine + RiskCheckedOrder — **M / MVP**

- **Files:** risk module, Kelly/vol-target, limits, kill switch defaults, long-only SELL semantics, unit tests  
- **Deps:** PR-02  
- **Description:** Last writer of size/SL/TP; checksum/expiry.

### PR-10: Signal service confluence + gating — **M / MVP**

- **Files:** confluence tables/rules, gating MVP, signal API, flags  
- **Deps:** PR-06, PR-07, PR-08a, PR-09  
- **Description:** Deterministic setups A/B/C; supervised confidence; RL hook stubbed off.

### PR-11a: Backtest sim loop + costs (kernel-ready) — **M / MVP**

- **Files:** backtest module, costs/slippage, walk-forward, baselines (SPY, EMA, rules-only)  
- **Deps:** PR-05, PR-06, PR-09 (can mock signal early)  
- **Description:** Shippable sim **before** full RL; shared kernel interfaces.

### PR-11b: Backtest integration with live signal module + reports — **S / MVP**

- **Deps:** PR-10, PR-11a  
- **Description:** Full reports to MinIO; bootstrap CI artifacts.

### PR-12: RL PPO MultiDiscrete single-symbol env + train — **L / Later (post-MVP paper OK)**

- **Files:** `rl_train`, Gymnasium spaces as specified, reward MVP λs, checkpoints, shadow eval vs LightGBM  
- **Deps:** PR-06, PR-08a, PR-11a  
- **Description:** No multi-algo ensemble. Shadow metrics only.

### PR-13: RL primary promotion path (optional) — **M / Later**

- **Deps:** PR-10, PR-12, paper soak evidence  
- **Description:** `ff_rl_policy=primary` only if OOS beat + disagreement HOLD behavior.

### PR-14: Execution paper Alpaca — **M / MVP**

- **Files:** execution module, RiskCheckedOrder verification, Alpaca paper, fills, reconciler  
- **Deps:** PR-09, PR-10  
- **Description:** E2E paper; mode=PAPER.

### PR-15: WebSocket + notifications + **thin ops UI** — **M / MVP**

- **Files:** WS stream, basic Next.js shell: dashboard PnL, halt button, signal list (minimal)  
- **Deps:** PR-14, PR-02  
- **Description:** Operators see paper system without full charts.

### PR-16: Web app auth polish + risk console — **M / Later-MVP parallel**

- **Deps:** PR-15  
- **Description:** Limits CRUD, broker connect UI, mode toggle, disclaimers.

### PR-17: Charts & signal UX — **M / Later**

- **Deps:** PR-16, PR-10  

### PR-18: Backtest UI — **S / Later**

- **Deps:** PR-11b, PR-16  

### PR-19: TradingView Pine + HMAC webhook — **M / Later**

- **Files:** pine scripts, webhook HMAC, modes, parity tests vs fixtures  
- **Deps:** PR-10, PR-14  
- **Description:** Live confirm default; TV-primary paper only. Vendor spike required.

### PR-20: Online learning + drift (optional) — **L / Later**

- **Deps:** PR-08a, PR-12  

### PR-20b: Paper Soak & Promotion Gate — **S / MVP (before live)**

- **Files:** `runbooks/paper_soak_checklist.md`, gate script comparing paper metrics to ship gates, audit sign-off API  
- **Deps:** PR-14, PR-15, ≥60 trading days evidence (process dependency)  
- **Description:** **Hard dependency** for PR-21. Not “recommended.”

### PR-21: Live trading Alpaca — **M / Later**

- **Files:** live credentials, `ff_live_trading`, preflight, tighter limits  
- **Deps:** **PR-20b (hard)**, PR-14, PR-15  
- **Description:** Confirm-mode TV if webhooks enabled.

### PR-22: Production hardening / K8s — **L / Later**

- **Deps:** stable paper/live  
- **Description:** Only if scale requires; Compose remains valid production for single-operator.

### PR sequencing (MVP cut highlighted)

```mermaid
flowchart TD
  P01[PR-01 Scaffold] --> P02[PR-02 Schema/Auth]
  P01 --> P05[PR-05 Indicators]
  P02 --> P03[PR-03 Bars/CA/Universe]
  P02 --> P04[PR-04 News stub]
  P02 --> P09[PR-09 Risk]
  P03 --> P06[PR-06 Features]
  P04 --> P06
  P05 --> P06
  P06 --> P07[PR-07 Regime]
  P06 --> P08a[PR-08a LightGBM]
  P07 --> P08a
  P06 --> P11a[PR-11a Backtest core]
  P09 --> P11a
  P08a --> P10[PR-10 Signal]
  P09 --> P10
  P10 --> P11b[PR-11b BT reports]
  P11a --> P11b
  P10 --> P14[PR-14 Paper Exec]
  P09 --> P14
  P14 --> P15[PR-15 WS + thin UI]
  P15 --> MVP[MVP CUT paper slice]
  MVP --> P20b[PR-20b Soak Gate]
  P11a --> P12[PR-12 RL Later]
  P12 --> P13[PR-13 RL primary]
  P15 --> P16[PR-16 Web full]
  P16 --> P17[PR-17 Charts]
  P14 --> P19[PR-19 TV]
  P20b --> P21[PR-21 Live]
  P21 --> P22[PR-22 K8s optional]
```

---

*End of design document — EliteQuant AI v1.2 Draft (meta-labeling + barrier defaults)*
