"""
Automatic continuous training on a global stock universe.
Retrains a simple meta-label classifier and caches chart signals.
"""

from __future__ import annotations

import json
import threading
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from common.config import load_defaults, project_root
from ml_core.chart_signals import build_training_matrix, generate_chart_signals
from app.routers.market import fetch_ohlcv, normalize_symbol
from app.routers.scanner import DEFAULT_UNIVERSE

_lock = threading.Lock()
_state: dict[str, Any] = {
    "running": False,
    "enabled": False,  # enable via API when user wants background retrain
    "last_train_at": None,
    "last_error": None,
    "symbols_trained": [],
    "samples": 0,
    "accuracy": None,
    "model_version": None,
    "cycle": 0,
    "latest_signals": {},  # symbol -> latest dict
}

_model = None
_thread: threading.Thread | None = None
_stop = threading.Event()


def get_status() -> dict[str, Any]:
    with _lock:
        return dict(_state)


def get_model():
    with _lock:
        return _model


def get_cached_latest(symbol: str) -> dict[str, Any] | None:
    with _lock:
        return _state["latest_signals"].get(normalize_symbol(symbol))


def set_enabled(enabled: bool) -> dict[str, Any]:
    with _lock:
        _state["enabled"] = enabled
        return dict(_state)


def _save_model(model, meta: dict[str, Any]) -> Path:
    root = project_root()
    art = root / "artifacts" / "models"
    art.mkdir(parents=True, exist_ok=True)
    path = art / "meta_labeler_auto.json"
    # store coefficients if logistic
    payload = {"meta": meta}
    try:
        if hasattr(model, "coef_"):
            payload["coef"] = model.coef_.tolist()
            payload["intercept"] = model.intercept_.tolist()
            payload["type"] = "logistic"
    except Exception:
        pass
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def train_once(symbols: list[str] | None = None) -> dict[str, Any]:
    global _model
    defaults = load_defaults()
    ind = defaults.get("indicators", {})
    min_votes = int(defaults.get("confluence", {}).get("min_indicator_votes", 3))
    universe = [normalize_symbol(s) for s in (symbols or DEFAULT_UNIVERSE)]

    X_all, y_all = [], []
    trained_syms = []
    latest_map: dict[str, Any] = {}

    for sym in universe:
        try:
            raw, source = fetch_ohlcv(sym, period="2y", interval="1d")
            if len(raw) < 80:
                continue
            X, y = build_training_matrix(raw, ind, horizon=5, min_votes=min_votes)
            if len(y) >= 20:
                X_all.append(X)
                y_all.append(y)
                trained_syms.append(sym)
            chart = generate_chart_signals(
                raw, indicator_params=ind, min_votes=min_votes, p_win_model=_model
            )
            latest_map[sym] = {
                **chart["latest"],
                "symbol": sym,
                "source": source,
                "markers_count": len(chart["markers"]),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        except Exception:
            continue

    acc = None
    model = None
    samples = 0
    if X_all:
        X = np.vstack(X_all)
        y = np.concatenate(y_all)
        samples = int(len(y))
        try:
            from sklearn.linear_model import LogisticRegression
            from sklearn.model_selection import train_test_split
            from sklearn.preprocessing import StandardScaler
            from sklearn.pipeline import Pipeline

            if len(np.unique(y)) >= 2 and samples >= 40:
                Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=42)
                model = Pipeline(
                    [
                        ("scaler", StandardScaler()),
                        (
                            "clf",
                            LogisticRegression(max_iter=500, class_weight="balanced"),
                        ),
                    ]
                )
                model.fit(Xtr, ytr)
                acc = float(model.score(Xte, yte))
            elif samples >= 20:
                model = Pipeline(
                    [
                        ("scaler", StandardScaler()),
                        ("clf", LogisticRegression(max_iter=500)),
                    ]
                )
                model.fit(X, y)
                acc = float(model.score(X, y))
        except Exception as e:
            with _lock:
                _state["last_error"] = f"train_model: {e}"

    version = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    with _lock:
        if model is not None:
            _model = model
            _state["model_version"] = version
            _state["accuracy"] = acc
        _state["samples"] = samples
        _state["symbols_trained"] = trained_syms
        _state["latest_signals"].update(latest_map)
        _state["last_train_at"] = datetime.now(timezone.utc).isoformat()
        _state["cycle"] = int(_state.get("cycle") or 0) + 1
        _state["last_error"] = None if model is not None or samples == 0 else _state.get("last_error")
        status = dict(_state)

    if model is not None:
        try:
            _save_model(model, {"version": version, "accuracy": acc, "samples": samples})
        except Exception:
            pass

    # re-score latest with new model
    if model is not None:
        for sym in trained_syms:
            try:
                raw, source = fetch_ohlcv(sym, period="1y", interval="1d")
                chart = generate_chart_signals(
                    raw, indicator_params=ind, min_votes=min_votes, p_win_model=model
                )
                with _lock:
                    _state["latest_signals"][sym] = {
                        **chart["latest"],
                        "symbol": sym,
                        "source": source,
                        "markers_count": len(chart["markers"]),
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                        "model_version": version,
                    }
            except Exception:
                continue

    with _lock:
        return dict(_state)


def _loop(interval_sec: int = 900) -> None:
    with _lock:
        _state["running"] = True
    while not _stop.is_set():
        try:
            with _lock:
                enabled = _state["enabled"]
            if enabled:
                train_once()
        except Exception as e:
            with _lock:
                _state["last_error"] = f"{e}\n{traceback.format_exc()[:500]}"
        _stop.wait(interval_sec)
    with _lock:
        _state["running"] = False


def start_background(interval_sec: int = 900) -> None:
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    # Don't train immediately on boot — keeps API responsive for region config UI
    _thread = threading.Thread(target=_loop, kwargs={"interval_sec": interval_sec}, daemon=True)
    _thread.start()


def stop_background() -> None:
    _stop.set()
