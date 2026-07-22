"""
Autonomous paper-trading brain (v0.7):
- Master indicator: trade only when ALL core conditions agree (high selectivity)
- Markets: India, US, China, Japan, Crypto
- Online RL + mistake memory
- $1000 paper book, auto buy/sell
- Fast loop (default 5s decision cycle; UI can poll 1s)

Research only. Not financial advice. No profit guarantee.
"""

from __future__ import annotations

import threading
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from common.config import load_defaults, project_root
from contracts.enums import ExecutionMode, Regime, Side
from contracts.signals import Signal
from ml_core.master_indicator import evaluate_master, flat_universe
from ml_core.rl_online import OnlineRLAgent
from ml_core.risk_engine import RiskReject, check_signal
from ml_core.strategies_intraday import evaluate_all_strategies
from app import state


def _fetch_ohlcv(symbol: str, period: str = "6mo", interval: str = "1d"):
    # Lazy import avoids circular import deadlock with app.main / market router
    from app.routers.market import fetch_ohlcv

    return fetch_ohlcv(symbol, period=period, interval=interval)


def _normalize_symbol(symbol: str) -> str:
    from app.routers.market import normalize_symbol

    return normalize_symbol(symbol)

_lock = threading.RLock()  # re-entrant: set_config/set_enabled call get_status under lock
_stop = threading.Event()
_thread: threading.Thread | None = None

_CAPITAL = 1000.0
_agent = OnlineRLAgent.load(project_root() / "artifacts" / "models" / "rl_online.json")

_open: dict[str, dict[str, Any]] = {}
_decisions: list[dict[str, Any]] = []
_last_scan: list[dict[str, Any]] = []

_status: dict[str, Any] = {
    "enabled": False,  # user starts after choosing regions
    "running": False,
    "mode": "all_indicators_agree",
    "regions": ["India", "US", "China", "Japan", "Crypto", "Forex"],
    "capital": _CAPITAL,
    "cycle": 0,
    "interval_sec": 30,  # keep server responsive; UI still polls 1s
    "ui_refresh_hint_ms": 1000,
    "last_cycle_at": None,
    "last_error": None,
    "last_pick": None,
    "message": "idle",
    "require_all": True,
    "disclaimer": (
        "AUTOPILOT paper trading for research/education only. "
        "All-indicator agreement reduces trades but does NOT guarantee profit. "
        "Not financial advice. Yahoo data is delayed — not true HFT. "
        "1s UI refresh is status only; trade decisions run on the autopilot interval."
    ),
}


def get_status() -> dict[str, Any]:
    # Copy under lock only — never do network I/O while holding lock
    with _lock:
        snap = dict(_status)
        open_pos = list(_open.values())
        decisions = list(_decisions[:30])
        scan = list(_last_scan[:20])
        regions = list(_status.get("regions") or [])
        rl_stats = _agent.stats()
    try:
        port = state.get_portfolio()
        port_j = port.model_dump(mode="json")
    except Exception:
        port_j = {"equity": _CAPITAL, "cash": _CAPITAL, "open_positions": 0, "drawdown_pct": 0}
    return {
        **snap,
        "rl": rl_stats,
        "open_positions": open_pos,
        "recent_decisions": decisions,
        "last_scan": scan,
        "portfolio": port_j,
        "universe_size": len(flat_universe(regions)),
    }


def set_enabled(enabled: bool) -> dict[str, Any]:
    with _lock:
        _status["enabled"] = enabled
        _status["message"] = "enabled" if enabled else "paused by user"
        return get_status()


def set_config(
    *,
    require_all: bool | None = None,
    interval_sec: int | None = None,
    regions: list[str] | None = None,
) -> dict[str, Any]:
    from ml_core.master_indicator import REGIONAL_UNIVERSE, flat_universe

    with _lock:
        if require_all is not None:
            _status["require_all"] = bool(require_all)
            _status["mode"] = "all_indicators_agree" if require_all else "majority_indicators"
        if interval_sec is not None:
            _status["interval_sec"] = int(max(3, min(300, interval_sec)))
        if regions is not None:
            # keep only known regions; require at least one
            valid = []
            for r in regions:
                key = str(r).strip()
                # title-case common ids
                for known in REGIONAL_UNIVERSE:
                    if key.lower() == known.lower():
                        valid.append(known)
                        break
            if not valid:
                valid = ["US"]
            _status["regions"] = valid
            _status["message"] = f"Trading regions: {', '.join(valid)} ({len(flat_universe(valid))} symbols)"
        return get_status()


def ensure_capital_1000() -> None:
    port = state.get_portfolio()
    if port.open_positions == 0 and port.equity > 50_000:
        state.reset_portfolio_to(1000.0)
        with _lock:
            _status["capital"] = 1000.0
            _status["message"] = "Paper capital set to $1000"


def _analyze_symbol(symbol: str, defaults: dict[str, Any], require_all: bool) -> dict[str, Any] | None:
    symbol = _normalize_symbol(symbol)
    try:
        raw, source = _fetch_ohlcv(symbol, period="6mo", interval="1d")
        if len(raw) < 60:
            return None
        master = evaluate_master(
            raw,
            indicator_params=defaults.get("indicators"),
            require_all=require_all,
        )
        # soft ensemble context for learning / display
        ens = evaluate_all_strategies(
            raw,
            indicator_params=defaults.get("indicators"),
            weights=_agent.strategy_weights,
        )
        # RL chooses among master side (strict) with mistake penalty
        blended = {
            "side": master["side"],
            "prob": master["prob"],
            "features": master.get("features") or ens.get("features") or [],
            "short_score": ens.get("short_score") or 0,
            "agree_count": master.get("buy_pass") if master["side"] == "BUY" else master.get("sell_pass"),
        }
        decision = _agent.choose(blended)
        # Hard override: if require_all and master is HOLD, force HOLD (no RL override to BUY)
        if require_all and master["side"] == "HOLD":
            decision = {
                **decision,
                "side": "HOLD",
                "reason": "master_not_unanimous",
                "prob": master["prob"],
            }
        # If master BUY/SELL, prefer master side unless RL forces HOLD on mistake
        if master["side"] in ("BUY", "SELL") and decision.get("side") != "HOLD":
            decision["side"] = master["side"]
            decision["prob"] = max(float(decision.get("prob") or 0), float(master["prob"]))

        edge = abs(float(decision.get("prob") or 0.5) - 0.5) * 2
        pass_n = int(master.get("buy_pass") if master["side"] == "BUY" else master.get("sell_pass") or 0)
        rank = edge * (1.0 + 0.05 * pass_n) * (1.0 - float(decision.get("penalty") or 0))
        if decision.get("side") == "BUY" and master.get("all_buy"):
            rank *= 1.35
        if decision.get("side") == "HOLD":
            rank *= 0.15

        return {
            "symbol": symbol,
            "source": source,
            "region": _region_of(symbol),
            "master": master,
            "ensemble": {
                "agree_count": ens.get("agree_count"),
                "long_score": ens.get("long_score"),
                "short_score": ens.get("short_score"),
                "votes": ens.get("votes"),
            },
            "decision": decision,
            "rank": float(rank),
            "price": master.get("price") or ens.get("price"),
        }
    except Exception as e:
        return {
            "symbol": symbol,
            "error": str(e),
            "rank": -1.0,
            "decision": {"side": "HOLD"},
            "master": {"side": "HOLD"},
        }


def _region_of(symbol: str) -> str:
    s = symbol.upper()
    if s.endswith("=X"):
        return "Forex"
    if s.endswith(".NS") or s.endswith(".BO"):
        return "India"
    if s.endswith(".T"):
        return "Japan"
    if s.endswith(".HK") or s in {"BABA", "PDD", "JD", "BIDU", "NIO"}:
        return "China"
    if s.endswith(".DE") or s.endswith(".AS") or s.endswith(".PA") or s.endswith(".L"):
        return "Europe"
    if s.endswith("-USD") or s in {"BTC-USD", "ETH-USD", "SOL-USD", "BNB-USD", "XRP-USD"}:
        return "Crypto"
    return "US"


def _settle_open(defaults: dict[str, Any], require_all: bool) -> list[dict[str, Any]]:
    settled = []
    for sym, pos in list(_open.items()):
        try:
            raw, _ = _fetch_ohlcv(sym, period="5d", interval="1d")
            px = float(raw["close"].iloc[-1])
            entry = float(pos["entry"])
            ret = (px - entry) / entry
            master = evaluate_master(
                raw, indicator_params=defaults.get("indicators"), require_all=require_all
            )
            # exit if master SELL (all bear conditions) OR stop/target
            should_exit = master.get("side") == "SELL" or master.get("all_sell") or ret <= -0.02 or ret >= 0.035
            if not should_exit:
                state.mark_to_market({sym: px})
                continue
            sig = Signal(
                symbol=sym,
                asof=datetime.now(timezone.utc),
                side=Side.SELL,
                confidence=float(master.get("prob") or 0.7),
                p_win=0.5,
                size_fraction=1.0,
                entry_ref=px,
                use_ml_for_size=False,
                reasons=["autopilot_exit"] + list(master.get("reasons") or [])[:3],
            )
            try:
                order = check_signal(
                    sig,
                    state.get_portfolio(),
                    state.get_kill(),
                    price=px,
                    defaults=defaults,
                    execution_mode=ExecutionMode.PAPER,
                )
                state.record_order(order)
                fill = state.apply_paper_fill(order, px)
            except Exception as e:
                settled.append({"symbol": sym, "error": str(e)})
                continue
            reward = float(ret) * (1.0 + 0.5 * float(pos.get("prob") or 0.5))
            _agent.update_from_trade(
                state=pos.get("state") or [],
                action="BUY",
                reward=reward,
                symbol=sym,
                strategy_votes=None,
                note=f"exit px={px:.4f} ret={ret:.4%} master={master.get('side')}",
            )
            del _open[sym]
            settled.append({"symbol": sym, "entry": entry, "exit": px, "ret": ret, "reward": reward, "fill": fill})
            _log_decision("SELL", sym, {"ret": ret, "reward": reward, "price": px, "master": master.get("side")})
        except Exception as e:
            settled.append({"symbol": sym, "error": str(e)})
    return settled


def _try_enter(pick: dict[str, Any], defaults: dict[str, Any]) -> dict[str, Any] | None:
    dec = pick.get("decision") or {}
    master = pick.get("master") or {}
    if dec.get("side") != "BUY":
        return {"status": "skip", "reason": f"side={dec.get('side')}"}
    if not master.get("all_buy") and _status.get("require_all", True):
        return {"status": "skip", "reason": "not_all_indicators_buy"}
    if pick["symbol"] in _open:
        return {"status": "skip", "reason": "already_open"}

    port = state.get_portfolio()
    if port.open_positions >= 4:
        return {"status": "skip", "reason": "max_positions"}

    price = float(pick.get("price") or master.get("price") or 0)
    if price <= 0:
        return {"status": "skip", "reason": "bad_price"}

    conf = float(dec.get("prob") or master.get("prob") or 0.7)
    sig = Signal(
        symbol=pick["symbol"],
        asof=datetime.now(timezone.utc),
        side=Side.BUY,
        confidence=conf,
        p_win=conf,
        size_fraction=min(0.30, max(0.10, conf - 0.35)),
        entry_ref=price,
        regime=Regime.TRENDING if (master.get("adx") or 0) >= 25 else Regime.RANGING,
        use_ml_for_size=True,
        reasons=["master_all_agree"] + list(master.get("reasons") or [])[:5],
    )
    try:
        order = check_signal(
            sig,
            port,
            state.get_kill(),
            price=price,
            defaults=defaults,
            execution_mode=ExecutionMode.PAPER,
            atr=price * 0.015,
        )
        state.record_order(order)
        fill = state.apply_paper_fill(order, price)
        state.add_signal(sig)
        _open[pick["symbol"]] = {
            "symbol": pick["symbol"],
            "side": "BUY",
            "entry": price,
            "qty": fill.get("qty"),
            "prob": conf,
            "state": master.get("features") or [],
            "opened_at": datetime.now(timezone.utc).isoformat(),
            "id": str(uuid4()),
            "checks": f"{master.get('buy_pass')}/{master.get('total_checks')}",
            "region": pick.get("region"),
        }
        _log_decision(
            "BUY",
            pick["symbol"],
            {
                "prob": conf,
                "rank": pick.get("rank"),
                "price": price,
                "qty": fill.get("qty"),
                "all_buy": master.get("all_buy"),
                "buy_pass": master.get("buy_pass"),
                "region": pick.get("region"),
            },
        )
        return {"status": "filled", "fill": fill, "order": order.model_dump(mode="json")}
    except RiskReject as e:
        state.record_reject(e.reason, pick["symbol"])
        return {"status": "rejected", "reason": e.reason}
    except ValueError as e:
        return {"status": "fail", "reason": str(e)}


def _log_decision(kind: str, symbol: str, meta: dict[str, Any]) -> None:
    _decisions.insert(
        0,
        {"id": str(uuid4()), "ts": datetime.now(timezone.utc).isoformat(), "kind": kind, "symbol": symbol, "meta": meta},
    )
    del _decisions[120:]


def run_cycle(symbols: list[str] | None = None) -> dict[str, Any]:
    defaults = load_defaults()
    ensure_capital_1000()
    with _lock:
        require_all = bool(_status.get("require_all", True))
        regions = list(_status.get("regions") or ["India", "US", "China", "Japan", "Crypto"])
        _status["message"] = "scanning India/US/China/Japan/Crypto…"

    universe = symbols or flat_universe(regions)
    universe = [_normalize_symbol(s) for s in universe]

    settled = _settle_open(defaults, require_all)

    results: list[dict[str, Any]] = []
    # Keep worker count low so API stays responsive under yfinance load
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {ex.submit(_analyze_symbol, s, defaults, require_all): s for s in universe}
        for fut in as_completed(futs):
            try:
                r = fut.result(timeout=45)
            except Exception as e:
                results.append({"symbol": "?", "error": str(e), "rank": -1, "decision": {"side": "HOLD"}})
                continue
            if r:
                results.append(r)

    ranked = sorted([r for r in results if not r.get("error")], key=lambda x: float(x.get("rank") or -1), reverse=True)
    # Prefer unanimous BUY
    buys = [
        r
        for r in ranked
        if (r.get("decision") or {}).get("side") == "BUY"
        and ((r.get("master") or {}).get("all_buy") or not require_all)
    ]
    pick = buys[0] if buys else None

    entry = None
    if pick:
        with _lock:
            m = pick.get("master") or {}
            _status["last_pick"] = {
                "symbol": pick["symbol"],
                "prob": (pick.get("decision") or {}).get("prob"),
                "rank": pick.get("rank"),
                "region": pick.get("region"),
                "buy_pass": m.get("buy_pass"),
                "total_checks": m.get("total_checks"),
                "all_buy": m.get("all_buy"),
                "reasons": m.get("reasons"),
                "failed": m.get("failed_buy"),
            }
            _status["message"] = f"BUY candidate {pick['symbol']} ({pick.get('region')})"
        entry = _try_enter(pick, defaults)
    else:
        with _lock:
            _status["last_pick"] = None
            _status["message"] = "No unanimous BUY — holding cash (discipline)"

    top_view = []
    for r in ranked[:20]:
        m = r.get("master") or {}
        d = r.get("decision") or {}
        top_view.append(
            {
                "symbol": r.get("symbol"),
                "region": r.get("region"),
                "side": d.get("side"),
                "prob": d.get("prob"),
                "rank": r.get("rank"),
                "price": r.get("price"),
                "buy_pass": m.get("buy_pass"),
                "sell_pass": m.get("sell_pass"),
                "all_buy": m.get("all_buy"),
                "all_sell": m.get("all_sell"),
                "failed_buy": (m.get("failed_buy") or [])[:4],
            }
        )

    with _lock:
        global _last_scan
        _last_scan = top_view
        _status["cycle"] = int(_status.get("cycle") or 0) + 1
        _status["last_cycle_at"] = datetime.now(timezone.utc).isoformat()
        _status["last_error"] = None
        if entry and entry.get("status") == "filled":
            _status["message"] = f"PAPER BUY filled {pick['symbol']}"
        elif not pick:
            _status["message"] = "No all-agree BUY this cycle"

    try:
        _agent.save(project_root() / "artifacts" / "models" / "rl_online.json")
    except Exception:
        pass

    return {
        "settled": settled,
        "scanned": len(results),
        "top": top_view,
        "pick": _status.get("last_pick"),
        "entry": entry,
        "rl": _agent.stats(),
        "portfolio": state.get_portfolio().model_dump(mode="json"),
        "mode": _status.get("mode"),
        "require_all": require_all,
    }


def _loop() -> None:
    with _lock:
        _status["running"] = True
    while not _stop.is_set():
        interval = 30
        try:
            with _lock:
                enabled = bool(_status.get("enabled"))
                interval = int(_status.get("interval_sec") or 30)
            if enabled:
                run_cycle()
            else:
                with _lock:
                    if _status.get("message") in (None, "idle", "starting (first scan shortly)…"):
                        _status["message"] = "paused — select regions, then Start auto trade"
        except Exception as e:
            with _lock:
                _status["last_error"] = f"{e}\n{traceback.format_exc()[:800]}"
                _status["message"] = "error in cycle"
            interval = 15
        _stop.wait(max(5, interval))
    with _lock:
        _status["running"] = False


def start_background(interval_sec: int = 5) -> None:
    global _thread
    with _lock:
        _status["interval_sec"] = int(max(3, interval_sec))
        _status["message"] = "starting (first scan shortly)…"
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, daemon=True, name="eq-autopilot")
    _thread.start()
    # Do not auto-scan on boot — wait until user enables after selecting regions


def stop_background() -> None:
    _stop.set()
