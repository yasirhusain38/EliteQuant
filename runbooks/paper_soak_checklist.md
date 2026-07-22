# Paper Soak & Promotion Gate Checklist

**Hard gate before live trading (PR-20b / DESIGN v1.2).**

## Exit criteria (ALL required)

- [ ] **≥ 60 trading days** of continuous paper trading
- [ ] **≥ 100 closed paper trades** (if 60 days elapse with fewer trades, **continue** until 100)
- [ ] 90 calendar days is a **soft planning estimate only** — not an early exit
- [ ] Paper metrics not worse than OOS ship gates by agreed band (e.g. Sharpe within 0.5 of OOS)
- [ ] No unresolved critical risk incidents (halt storms, data stale, desync)
- [ ] Kill switch drill completed (engage + clear; confirm no auto-flatten unless configured)
- [ ] Reconciliation: broker positions match internal ledger for last 10 trading days
- [ ] Cost stress: paper PF remains > 1.0 under 2× modeled slippage
- [ ] Written sign-off in audit log (`models/promote` + risk officer)

## Minimum ship gates (OOS backtest — prerequisite)

| Gate | Requirement |
|------|-------------|
| Baselines | OOS Sharpe > buy-and-hold SPY **and** > EMA cross |
| MaxDD | OOS MaxDD < 25% |
| Profit factor | OOS PF > 1.2 |
| Degradation | Train − Test Sharpe < 0.8 (block if > 1.2) |
| Trade count | ≥ 200 OOS trades (or documented exception) |
| Artifacts | Bootstrap CI, blotter, baselines table stored |

## Aspirational targets (research only — not required to ship)

Sharpe > 1.8, PF > 2.5, ann. return > 25%, MaxDD < 18% — **not** simultaneous hard gates.

## Live enablement

1. `FF_LIVE_TRADING=false` until this checklist is complete  
2. Live defaults: **confirm-mode** (native ML/rules required if TV enabled)  
3. Tighter risk limits for first 10 live trading days  
4. `AUTO_FLATTEN_ON_HALT=false` unless explicitly approved  

**Not financial advice. Capital at risk.**
