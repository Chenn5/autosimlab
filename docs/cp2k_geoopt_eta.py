
#!/usr/bin/env python3
"""
cp2k_geoopt_eta.py

Estimate remaining work and ETA for a CP2K GEO_OPT run from its stdout log.

What it does
------------
1. Parse completed geometry-optimization steps from a CP2K output file.
2. Extract per-step walltime ("Used time"), convergence metrics, and approximate
   electronic-structure work (SCF/OUTER_SCF/force-evaluation counts).
3. Fit short-window robust online models:
      - log-gap decay for the 4 GEO_OPT convergence criteria
      - SCF steps as a function of current difficulty
      - force evaluations as a function of current difficulty
      - step walltime as a function of SCF/OUTER_SCF/force-evaluation counts
4. Forecast remaining geometry steps, remaining work, and ETA.
5. Optionally produce P50/P90 intervals by Monte Carlo sampling of fitted
   parameter covariance.

The script is conservative about parser assumptions:
- It targets the common CP2K GEO_OPT block containing:
    "Informations at step = ..."
    "Used time = ..."
    "Convergence check :"
    "Max. step size", "RMS step size", "Max. gradient", "RMS gradient"
- It recognizes both inner SCF summaries:
    "*** SCF run converged in N steps ***"
    "Leaving inner SCF loop after reaching N steps."
- It also recognizes OUTER_SCF summaries:
    "outer SCF loop converged in M iterations or N steps"
    "outer SCF loop FAILED to converge after M iterations or N steps"

If your log format differs slightly, edit the regex section near the top.
"""
from __future__ import annotations

import argparse
import dataclasses
from dataclasses import dataclass, asdict
import json
import math
import os
import re
import sys
import time as _time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np


FLOAT_RE = r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[Ee][-+]?\d+)?"

# ----------------------------- Regex patterns ------------------------------ #

STEP_START_RE = re.compile(
    r"[-\s]*Inform\w*\s+at\s+step\s*=\s*(\d+)", re.IGNORECASE
)
STEP_END_RE = re.compile(r"^\s*-{20,}\s*$")
OPTIMIZER_RE = re.compile(r"Optimization Method\s*=\s*([A-Za-z0-9_]+)", re.IGNORECASE)
USED_TIME_RE = re.compile(rf"Used time\s*=\s*({FLOAT_RE})", re.IGNORECASE)

MAX_STEP_RE = re.compile(rf"Max\.\s*step size\s*=\s*({FLOAT_RE})", re.IGNORECASE)
MAX_STEP_LIM_RE = re.compile(rf"Conv\.\s*limit for step size\s*=\s*({FLOAT_RE})", re.IGNORECASE)
RMS_STEP_RE = re.compile(rf"RMS\s*step size\s*=\s*({FLOAT_RE})", re.IGNORECASE)
RMS_STEP_LIM_RE = re.compile(rf"Conv\.\s*limit for RMS step\s*=\s*({FLOAT_RE})", re.IGNORECASE)
MAX_GRAD_RE = re.compile(rf"Max\.\s*gradient\s*=\s*({FLOAT_RE})", re.IGNORECASE)
MAX_GRAD_LIM_RE = re.compile(rf"Conv\.\s*limit for gradients\s*=\s*({FLOAT_RE})", re.IGNORECASE)
RMS_GRAD_RE = re.compile(rf"RMS\s*gradient\s*=\s*({FLOAT_RE})", re.IGNORECASE)
RMS_GRAD_LIM_RE = re.compile(rf"Conv\.\s*limit for RMS grad\.\s*=\s*({FLOAT_RE})", re.IGNORECASE)

INNER_SCF_CONV_RE = re.compile(
    r"\*\*\*\s*SCF run converged in\s*(\d+)\s*steps\s*\*\*\*", re.IGNORECASE
)
INNER_SCF_FAIL_RE = re.compile(
    r"Leaving inner SCF loop after reaching\s*(\d+)\s*steps", re.IGNORECASE
)
OUTER_SCF_CONV_RE = re.compile(
    r"outer\s+SCF\s+loop\s+converged\s+in\s*(\d+)\s*iterations\s+or\s*(\d+)\s*steps",
    re.IGNORECASE,
)
OUTER_SCF_FAIL_RE = re.compile(
    r"outer\s+SCF\s+loop\s+FAILED\s+to\s+converge\s+after\s*(\d+)\s*iterations\s+or\s*(\d+)\s*steps",
    re.IGNORECASE,
)
COMPLETED_RE = re.compile(r"GEOMETRY OPTIMIZATION COMPLETED", re.IGNORECASE)

# Very lightweight CP2K input-ish parser for either original .inp or echoed input in stdout.
SECTION_START_RE = re.compile(r"^\s*&([A-Za-z0-9_]+)(?:\s|$)")
SECTION_END_RE = re.compile(r"^\s*&END(?:\s+([A-Za-z0-9_]+))?", re.IGNORECASE)


# ------------------------------- Data model -------------------------------- #

@dataclass
class GeoStep:
    step: int
    optimizer: Optional[str]
    used_time_s: Optional[float]
    force_evals: int
    scf_inner_steps: int
    outer_scf_iters: int
    max_dr: Optional[float]
    max_dr_tol: Optional[float]
    rms_dr: Optional[float]
    rms_dr_tol: Optional[float]
    max_force: Optional[float]
    max_force_tol: Optional[float]
    rms_force: Optional[float]
    rms_force_tol: Optional[float]

    @property
    def complete(self) -> bool:
        vals = [
            self.used_time_s,
            self.max_dr,
            self.max_dr_tol,
            self.rms_dr,
            self.rms_dr_tol,
            self.max_force,
            self.max_force_tol,
            self.rms_force,
            self.rms_force_tol,
        ]
        return all(v is not None for v in vals)

    def criteria(self) -> Dict[str, Tuple[float, float]]:
        if not self.complete:
            raise ValueError("Incomplete GeoStep criteria.")
        return {
            "MAX_DR": (float(self.max_dr), float(self.max_dr_tol)),
            "RMS_DR": (float(self.rms_dr), float(self.rms_dr_tol)),
            "MAX_FORCE": (float(self.max_force), float(self.max_force_tol)),
            "RMS_FORCE": (float(self.rms_force), float(self.rms_force_tol)),
        }


@dataclass
class ParsedConfig:
    max_iter: Optional[int] = None
    optimizer: Optional[str] = None
    max_f_per_iter: Optional[int] = None
    max_dr_tol: Optional[float] = None
    rms_dr_tol: Optional[float] = None
    max_force_tol: Optional[float] = None
    rms_force_tol: Optional[float] = None
    scf_max_scf: Optional[int] = None
    scf_eps: Optional[float] = None
    outer_max_scf: Optional[int] = None
    outer_eps: Optional[float] = None


@dataclass
class TrendFit:
    name: str
    slope: float
    intercept: float
    cov: np.ndarray
    current_y: float
    recent_values: List[float]


@dataclass
class LinearFit:
    beta: np.ndarray
    cov: np.ndarray
    residual_scale: float
    ok: bool
    feature_names: Tuple[str, ...]


@dataclass
class Estimate:
    status: str
    current_step: int
    max_iter: Optional[int]
    optimizer: Optional[str]
    completed: bool

    eta_seconds_p50: float
    eta_seconds_p90: float
    eta_seconds_point: float

    remaining_steps_p50: int
    remaining_steps_p90: int
    remaining_steps_point: int

    remaining_force_evals_p50: float
    remaining_force_evals_p90: float
    remaining_force_evals_point: float

    remaining_scf_steps_p50: float
    remaining_scf_steps_p90: float
    remaining_scf_steps_point: float

    criteria: Dict[str, Dict[str, float]]
    parser_notes: List[str]
    model_notes: List[str]


# ------------------------------ Math helpers -------------------------------- #

EPS = 1e-12


def safe_float(text: str) -> Optional[float]:
    try:
        return float(text.replace("D", "E").replace("d", "e"))
    except Exception:
        return None


def median_abs_deviation(x: np.ndarray) -> float:
    x = np.asarray(x, dtype=float)
    if x.size == 0:
        return 0.0
    med = np.median(x)
    return np.median(np.abs(x - med))


def robust_wls(
    X: np.ndarray,
    y: np.ndarray,
    base_weights: Optional[np.ndarray] = None,
    huber_delta: float = 1.5,
    max_iter: int = 20,
    tol: float = 1e-9,
) -> LinearFit:
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float).reshape(-1)
    n, p = X.shape
    if n == 0:
        return LinearFit(
            beta=np.zeros(p),
            cov=np.eye(p) * np.nan,
            residual_scale=np.nan,
            ok=False,
            feature_names=tuple(f"x{i}" for i in range(p)),
        )
    if base_weights is None:
        base_weights = np.ones(n, dtype=float)
    else:
        base_weights = np.asarray(base_weights, dtype=float).reshape(-1)
    base_weights = np.clip(base_weights, 1e-12, None)

    def solve(w: np.ndarray) -> np.ndarray:
        sw = np.sqrt(w)[:, None]
        Xw = X * sw
        yw = y * sw[:, 0]
        beta, *_ = np.linalg.lstsq(Xw, yw, rcond=None)
        return beta

    beta = solve(base_weights)
    for _ in range(max_iter):
        resid = y - X @ beta
        scale = 1.4826 * median_abs_deviation(resid)
        if not np.isfinite(scale) or scale < 1e-10:
            scale = float(np.sqrt(np.mean((resid ** 2) + 1e-16)))
        scale = max(scale, 1e-10)
        r = resid / scale
        huber = np.ones_like(r)
        mask = np.abs(r) > huber_delta
        huber[mask] = huber_delta / np.abs(r[mask])
        w = base_weights * huber
        beta_new = solve(w)
        if np.linalg.norm(beta_new - beta) < tol * (1.0 + np.linalg.norm(beta)):
            beta = beta_new
            base_weights = w
            break
        beta = beta_new
        base_weights = w

    resid = y - X @ beta
    dof = max(n - p, 1)
    sigma2 = float(np.sum(base_weights * resid ** 2) / dof)
    XtWX = X.T @ (base_weights[:, None] * X)
    try:
        cov = sigma2 * np.linalg.pinv(XtWX)
        ok = True
    except np.linalg.LinAlgError:
        cov = np.eye(p) * np.nan
        ok = False
    return LinearFit(
        beta=beta,
        cov=cov,
        residual_scale=float(np.sqrt(max(sigma2, 0.0))),
        ok=ok,
        feature_names=tuple(f"x{i}" for i in range(p)),
    )


def decay_weights(steps: Sequence[int], decay: float) -> np.ndarray:
    arr = np.asarray(steps, dtype=float)
    if arr.size == 0:
        return np.array([], dtype=float)
    return decay ** (arr.max() - arr)


def ewma(values: Sequence[float], alpha: float = 0.55, default: float = 0.0) -> float:
    vals = [float(v) for v in values if v is not None and np.isfinite(v)]
    if not vals:
        return default
    acc = vals[0]
    for v in vals[1:]:
        acc = alpha * v + (1.0 - alpha) * acc
    return float(acc)


def quantile(values: Sequence[float], q: float, default: float = 0.0) -> float:
    vals = np.asarray([float(v) for v in values if v is not None and np.isfinite(v)], dtype=float)
    if vals.size == 0:
        return default
    return float(np.quantile(vals, q))


def clip_int(x: float, low: int, high: int) -> int:
    return int(min(max(int(round(x)), low), high))


def fmt_seconds(seconds: Optional[float]) -> str:
    if seconds is None or not np.isfinite(seconds):
        return "NA"
    s = int(round(seconds))
    days, s = divmod(s, 86400)
    hours, s = divmod(s, 3600)
    minutes, s = divmod(s, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours or parts:
        parts.append(f"{hours}h")
    if minutes or parts:
        parts.append(f"{minutes}m")
    parts.append(f"{s}s")
    return " ".join(parts)


def ensure_psd(cov: np.ndarray, jitter: float = 1e-10) -> np.ndarray:
    cov = np.asarray(cov, dtype=float)
    cov = 0.5 * (cov + cov.T)
    # Add jitter until Cholesky works.
    for _ in range(8):
        try:
            np.linalg.cholesky(cov + np.eye(cov.shape[0]) * jitter)
            return cov + np.eye(cov.shape[0]) * jitter
        except np.linalg.LinAlgError:
            jitter *= 10.0
    # Fall back to diagonalized non-negative eigen spectrum.
    vals, vecs = np.linalg.eigh(cov)
    vals = np.clip(vals, 0.0, None) + jitter
    return (vecs * vals) @ vecs.T


def mvn_sample(mean: np.ndarray, cov: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    mean = np.asarray(mean, dtype=float)
    cov = ensure_psd(np.asarray(cov, dtype=float))
    try:
        return rng.multivariate_normal(mean, cov, check_valid="ignore")
    except Exception:
        return mean.copy()


# ------------------------------ Parsing logic ------------------------------- #

@dataclass
class SegmentStats:
    inner_events: int = 0
    inner_steps: int = 0
    outer_events: int = 0
    outer_iters: int = 0
    outer_total_steps: int = 0
    inner_failures: int = 0
    outer_failures: int = 0

    def absorb_line(self, line: str) -> None:
        m = OUTER_SCF_CONV_RE.search(line)
        if m:
            self.outer_events += 1
            self.outer_iters += int(m.group(1))
            self.outer_total_steps += int(m.group(2))
            return
        m = OUTER_SCF_FAIL_RE.search(line)
        if m:
            self.outer_events += 1
            self.outer_failures += 1
            self.outer_iters += int(m.group(1))
            self.outer_total_steps += int(m.group(2))
            return
        m = INNER_SCF_CONV_RE.search(line)
        if m:
            self.inner_events += 1
            self.inner_steps += int(m.group(1))
            return
        m = INNER_SCF_FAIL_RE.search(line)
        if m:
            self.inner_events += 1
            self.inner_failures += 1
            self.inner_steps += int(m.group(1))
            return

    def materialize(self) -> Tuple[int, int, int]:
        if self.outer_events > 0:
            force_evals = self.outer_events
            scf_steps = self.outer_total_steps
            outer_iters = self.outer_iters
        else:
            force_evals = self.inner_events if self.inner_events > 0 else 1
            scf_steps = self.inner_steps
            outer_iters = 0
        force_evals = max(1, int(force_evals))
        scf_steps = max(0, int(scf_steps))
        outer_iters = max(0, int(outer_iters))
        return force_evals, scf_steps, outer_iters


def strip_comments(line: str) -> str:
    # Good enough for CP2K-style input; does not try to preserve quoted '#' or '!'.
    for token in ("!", "#"):
        pos = line.find(token)
        if pos >= 0:
            line = line[:pos]
    return line.strip()


def parse_input_like_text(text: str) -> ParsedConfig:
    cfg = ParsedConfig()
    stack: List[str] = []

    def current_path() -> Tuple[str, ...]:
        return tuple(stack)

    for raw in text.splitlines():
        line = strip_comments(raw)
        if not line:
            continue
        m_end = SECTION_END_RE.match(line)
        if m_end:
            if stack:
                stack.pop()
            continue
        m_start = SECTION_START_RE.match(line)
        if m_start:
            name = m_start.group(1).upper()
            if name != "END":
                stack.append(name)
            continue

        parts = line.split()
        if len(parts) < 2:
            continue
        key = parts[0].upper()
        value = parts[1]

        path = current_path()
        if path[-2:] == ("MOTION", "GEO_OPT"):
            if key == "MAX_ITER":
                v = safe_float(value)
                if v is not None:
                    cfg.max_iter = int(v)
            elif key == "OPTIMIZER":
                cfg.optimizer = value.upper()
            elif key == "MAX_DR":
                cfg.max_dr_tol = safe_float(value)
            elif key == "RMS_DR":
                cfg.rms_dr_tol = safe_float(value)
            elif key == "MAX_FORCE":
                cfg.max_force_tol = safe_float(value)
            elif key == "RMS_FORCE":
                cfg.rms_force_tol = safe_float(value)

        if path[-3:] == ("MOTION", "GEO_OPT", "LBFGS") and key == "MAX_F_PER_ITER":
            v = safe_float(value)
            if v is not None:
                cfg.max_f_per_iter = int(v)

        if path[-3:] == ("FORCE_EVAL", "DFT", "SCF"):
            if key == "MAX_SCF":
                v = safe_float(value)
                if v is not None:
                    cfg.scf_max_scf = int(v)
            elif key == "EPS_SCF":
                cfg.scf_eps = safe_float(value)

        if path[-4:] == ("FORCE_EVAL", "DFT", "SCF", "OUTER_SCF"):
            if key == "MAX_SCF":
                v = safe_float(value)
                if v is not None:
                    cfg.outer_max_scf = int(v)
            elif key == "EPS_SCF":
                cfg.outer_eps = safe_float(value)

    return cfg


def parse_geo_steps_from_log(text: str) -> Tuple[List[GeoStep], bool, List[str]]:
    lines = text.splitlines()
    steps: List[GeoStep] = []
    completed = False
    notes: List[str] = []

    pending_segment = SegmentStats()
    current: Optional[Dict[str, Any]] = None
    current_started = False

    def finalize_current() -> None:
        nonlocal current
        if current is None:
            return
        force_evals, scf_steps, outer_iters = current["segment"].materialize()
        step = GeoStep(
            step=int(current["step"]),
            optimizer=current.get("optimizer"),
            used_time_s=current.get("used_time_s"),
            force_evals=force_evals,
            scf_inner_steps=scf_steps,
            outer_scf_iters=outer_iters,
            max_dr=current.get("max_dr"),
            max_dr_tol=current.get("max_dr_tol"),
            rms_dr=current.get("rms_dr"),
            rms_dr_tol=current.get("rms_dr_tol"),
            max_force=current.get("max_force"),
            max_force_tol=current.get("max_force_tol"),
            rms_force=current.get("rms_force"),
            rms_force_tol=current.get("rms_force_tol"),
        )
        steps.append(step)
        current = None

    for line in lines:
        if COMPLETED_RE.search(line):
            completed = True

        # Segment stats always accumulate outside of finished step block boundaries.
        pending_segment.absorb_line(line)

        m_step = STEP_START_RE.search(line)
        if m_step:
            if current is not None:
                finalize_current()
            current = {
                "step": int(m_step.group(1)),
                "segment": dataclasses.replace(pending_segment),
                "optimizer": None,
                "used_time_s": None,
                "max_dr": None,
                "max_dr_tol": None,
                "rms_dr": None,
                "rms_dr_tol": None,
                "max_force": None,
                "max_force_tol": None,
                "rms_force": None,
                "rms_force_tol": None,
            }
            pending_segment = SegmentStats()
            current_started = True
            continue

        if current is None:
            continue

        m = OPTIMIZER_RE.search(line)
        if m:
            current["optimizer"] = m.group(1).upper()
        m = USED_TIME_RE.search(line)
        if m:
            current["used_time_s"] = safe_float(m.group(1))
        m = MAX_STEP_RE.search(line)
        if m:
            current["max_dr"] = safe_float(m.group(1))
        m = MAX_STEP_LIM_RE.search(line)
        if m:
            current["max_dr_tol"] = safe_float(m.group(1))
        m = RMS_STEP_RE.search(line)
        if m:
            current["rms_dr"] = safe_float(m.group(1))
        m = RMS_STEP_LIM_RE.search(line)
        if m:
            current["rms_dr_tol"] = safe_float(m.group(1))
        m = MAX_GRAD_RE.search(line)
        if m:
            current["max_force"] = safe_float(m.group(1))
        m = MAX_GRAD_LIM_RE.search(line)
        if m:
            current["max_force_tol"] = safe_float(m.group(1))
        m = RMS_GRAD_RE.search(line)
        if m:
            current["rms_force"] = safe_float(m.group(1))
        m = RMS_GRAD_LIM_RE.search(line)
        if m:
            current["rms_force_tol"] = safe_float(m.group(1))

        # Not strictly needed, but helps when the file ends mid-run or step blocks are cleanly closed.
        if current_started and STEP_END_RE.match(line) and current.get("used_time_s") is not None:
            current_started = False

    if current is not None:
        finalize_current()

    if not steps:
        notes.append("No GEO_OPT step blocks were found.")
        return steps, completed, notes

    # Keep only complete steps, but mention how many were dropped.
    full_steps = [s for s in steps if s.complete]
    dropped = len(steps) - len(full_steps)
    if dropped:
        notes.append(f"Dropped {dropped} incomplete step block(s).")
    steps = full_steps

    # Normalize missing optimizer from neighbors.
    last_opt = None
    for s in steps:
        if s.optimizer:
            last_opt = s.optimizer
        else:
            s.optimizer = last_opt

    # Heuristic sanity checks.
    zero_scf = sum(1 for s in steps if s.scf_inner_steps <= 0)
    if zero_scf:
        notes.append(
            f"{zero_scf}/{len(steps)} parsed step(s) had no explicit SCF step count; "
            "the time model may fall back to walltime-only behavior."
        )

    return steps, completed, notes


# ----------------------------- Estimation core ------------------------------ #

def build_trend_fits(
    steps: Sequence[GeoStep],
    window: int,
    decay: float,
    huber_delta: float,
) -> List[TrendFit]:
    recent = list(steps[-max(2, min(window, len(steps))):])
    xs = np.asarray([s.step for s in recent], dtype=float)
    weights = decay_weights(xs, decay)
    fields = ["MAX_DR", "RMS_DR", "MAX_FORCE", "RMS_FORCE"]
    result: List[TrendFit] = []

    last = recent[-1]
    crit = last.criteria()
    for name in fields:
        ys = np.asarray([math.log(max(s.criteria()[name][0] / s.criteria()[name][1], 1.0)) for s in recent], dtype=float)
        X = np.column_stack([np.ones_like(xs), xs])
        fit = robust_wls(X, ys, weights, huber_delta=huber_delta)
        intercept, slope = float(fit.beta[0]), float(fit.beta[1])
        current_y = float(math.log(max(crit[name][0] / crit[name][1], 1.0)))
        result.append(
            TrendFit(
                name=name,
                slope=slope,
                intercept=intercept,
                cov=fit.cov,
                current_y=current_y,
                recent_values=ys.tolist(),
            )
        )
    return result


@dataclass
class TimeModelBundle:
    scf_fit: Optional[LinearFit]
    fe_fit: Optional[LinearFit]
    tau_fit: Optional[LinearFit]
    o_hat: float
    tau_floor: float
    fallback_tau: float
    fallback_fe_upper: int
    fallback_mode: str


def build_time_models(
    steps: Sequence[GeoStep],
    trend_fits: Sequence[TrendFit],
    window: int,
    decay: float,
    huber_delta: float,
) -> TimeModelBundle:
    recent = list(steps[-max(2, min(window, len(steps))):])
    xs = np.asarray([s.step for s in recent], dtype=float)
    weights = decay_weights(xs, decay)

    # Difficulty = max log-gap among the 4 criteria.
    d = np.asarray([
        max(
            math.log(max(s.max_dr / s.max_dr_tol, 1.0)),
            math.log(max(s.rms_dr / s.rms_dr_tol, 1.0)),
            math.log(max(s.max_force / s.max_force_tol, 1.0)),
            math.log(max(s.rms_force / s.rms_force_tol, 1.0)),
        )
        for s in recent
    ], dtype=float)

    s_hist = np.asarray([max(0, s.scf_inner_steps) for s in recent], dtype=float)
    f_hist = np.asarray([max(1, s.force_evals) for s in recent], dtype=float)
    o_hist = np.asarray([max(0, s.outer_scf_iters) for s in recent], dtype=float)
    tau_hist = np.asarray([max(0.0, s.used_time_s or 0.0) for s in recent], dtype=float)

    o_hat = ewma(o_hist.tolist(), alpha=0.55, default=0.0)
    tau_floor = quantile(tau_hist.tolist(), 0.10, default=max(0.0, ewma(tau_hist.tolist())))
    fallback_tau = ewma(tau_hist.tolist(), alpha=0.60, default=float(np.median(tau_hist)) if tau_hist.size else 0.0)
    fallback_fe_upper = max(1, int(math.ceil(max(np.max(f_hist) if f_hist.size else 1.0, quantile(f_hist.tolist(), 0.9, 1.0)))))

    scf_fit = None
    fe_fit = None
    tau_fit = None
    fallback_mode = "full"

    if np.count_nonzero(s_hist) >= 3 and len(recent) >= 3:
        Xs = np.column_stack([np.ones_like(d), d])
        scf_fit = robust_wls(Xs, s_hist, weights, huber_delta=huber_delta)

    if len(recent) >= 3:
        Xf = np.column_stack([np.ones_like(d), d])
        fe_fit = robust_wls(Xf, f_hist, weights, huber_delta=huber_delta)

    if scf_fit is not None and len(recent) >= 3:
        Xt = np.column_stack([np.ones_like(s_hist), s_hist, o_hist, f_hist])
        tau_fit = robust_wls(Xt, tau_hist, weights, huber_delta=huber_delta)
        fallback_mode = "full"
    elif len(recent) >= 3:
        # Fall back to tau ~ [1, d, f]
        Xt = np.column_stack([np.ones_like(d), d, f_hist])
        tau_fit = robust_wls(Xt, tau_hist, weights, huber_delta=huber_delta)
        fallback_mode = "tau_from_difficulty"
    else:
        fallback_mode = "ewma_only"

    return TimeModelBundle(
        scf_fit=scf_fit,
        fe_fit=fe_fit,
        tau_fit=tau_fit,
        o_hat=float(o_hat),
        tau_floor=float(tau_floor),
        fallback_tau=float(fallback_tau),
        fallback_fe_upper=int(fallback_fe_upper),
        fallback_mode=fallback_mode,
    )


def infer_force_eval_upper(
    optimizer: Optional[str],
    recent_steps: Sequence[GeoStep],
    cfg: ParsedConfig,
) -> int:
    hist = [max(1, s.force_evals) for s in recent_steps]
    hist_upper = max(hist) if hist else 1
    q90 = int(math.ceil(quantile(hist, 0.90, default=float(hist_upper))))
    if optimizer == "LBFGS" and cfg.max_f_per_iter is not None:
        return max(1, int(cfg.max_f_per_iter))
    return max(1, hist_upper, q90)


def simulate_forecast(
    current_step: int,
    max_steps_left: int,
    trend_params: Dict[str, Tuple[float, float]],  # name -> (current_y, slope)
    time_bundle: TimeModelBundle,
    optimizer: Optional[str],
    recent_steps: Sequence[GeoStep],
    cfg: ParsedConfig,
    scf_beta: Optional[np.ndarray] = None,
    fe_beta: Optional[np.ndarray] = None,
    tau_beta: Optional[np.ndarray] = None,
) -> Tuple[int, float, float, float]:
    # Return (remaining_steps, eta_seconds, remaining_force_evals, remaining_scf_steps)
    if max_steps_left <= 0:
        return 0, 0.0, 0.0, 0.0

    bmin = 0.03
    nrem_candidates = []
    for name, (current_y, slope) in trend_params.items():
        if current_y <= 0.0:
            nrem_i = 0
        elif slope < -bmin:
            nrem_i = int(math.ceil(current_y / (-slope)))
        else:
            nrem_i = max_steps_left
        nrem_candidates.append(nrem_i)
    nrem = min(max_steps_left, max(nrem_candidates) if nrem_candidates else max_steps_left)

    if nrem <= 0:
        return 0, 0.0, 0.0, 0.0

    if scf_beta is None and time_bundle.scf_fit is not None:
        scf_beta = time_bundle.scf_fit.beta
    if fe_beta is None and time_bundle.fe_fit is not None:
        fe_beta = time_bundle.fe_fit.beta
    if tau_beta is None and time_bundle.tau_fit is not None:
        tau_beta = time_bundle.tau_fit.beta

    fe_upper = infer_force_eval_upper(optimizer, recent_steps, cfg)
    reject_ewma = ewma([max(0, s.force_evals - 1) for s in recent_steps], alpha=0.55, default=0.0)

    eta = 0.0
    fe_rem = 0.0
    scf_rem = 0.0

    for u in range(1, nrem + 1):
        # Difficulty forecast anchored at current observed log-gap.
        yhat = {
            name: max(0.0, current_y + slope * u)
            for name, (current_y, slope) in trend_params.items()
        }
        dhat = max(yhat.values()) if yhat else 0.0

        if scf_beta is not None and len(scf_beta) >= 2:
            s_hat = max(1.0, float(scf_beta[0] + scf_beta[1] * dhat))
        else:
            # Conservative fallback: recent EWMA with slight taper toward easier convergence.
            recent_s = [s.scf_inner_steps for s in recent_steps if s.scf_inner_steps > 0]
            base = ewma(recent_s, alpha=0.60, default=max(1.0, len(recent_steps)))
            s_hat = max(1.0, base * (0.85 + 0.15 * (dhat / max(max(v[0] for v in trend_params.values()), 1.0))))

        if optimizer == "BFGS":
            f_hat = max(1.0, 1.0 + reject_ewma)
        elif fe_beta is not None and len(fe_beta) >= 2:
            f_hat = float(clip_int(fe_beta[0] + fe_beta[1] * dhat, 1, fe_upper))
        else:
            f_hat = float(max(1, int(round(ewma([s.force_evals for s in recent_steps], alpha=0.60, default=1.0)))))
            f_hat = float(min(f_hat, fe_upper))

        o_hat = max(0.0, float(time_bundle.o_hat))

        if tau_beta is not None:
            if len(tau_beta) == 4:  # [1, s, o, f]
                tau_hat = float(tau_beta[0] + tau_beta[1] * s_hat + tau_beta[2] * o_hat + tau_beta[3] * f_hat)
            elif len(tau_beta) == 3:  # [1, d, f]
                tau_hat = float(tau_beta[0] + tau_beta[1] * dhat + tau_beta[2] * f_hat)
            else:
                tau_hat = float(time_bundle.fallback_tau)
        else:
            tau_hat = float(time_bundle.fallback_tau)

        tau_hat = max(time_bundle.tau_floor, tau_hat)

        eta += tau_hat
        fe_rem += f_hat
        scf_rem += s_hat

    return int(nrem), float(eta), float(fe_rem), float(scf_rem)


def estimate_eta(
    steps: Sequence[GeoStep],
    cfg: ParsedConfig,
    completed: bool,
    parser_notes: Sequence[str],
    window_conv: int = 8,
    window_time: int = 6,
    decay: float = 0.75,
    huber_delta: float = 1.5,
    mc_samples: int = 200,
    seed: int = 7,
    force_max_iter: Optional[int] = None,
) -> Estimate:
    if not steps:
        raise ValueError("No complete GEO_OPT steps available.")

    last = steps[-1]
    optimizer = (cfg.optimizer or last.optimizer or "").upper() or None
    max_iter = force_max_iter if force_max_iter is not None else cfg.max_iter

    # Criteria snapshot from latest completed step.
    criteria = {}
    for name, (value, limit) in last.criteria().items():
        ratio = value / limit if limit else float("inf")
        criteria[name] = {
            "value": float(value),
            "limit": float(limit),
            "ratio": float(ratio),
            "log_gap": float(math.log(max(ratio, 1.0))),
        }

    already_converged = all(v["ratio"] <= 1.0 + 1e-12 for v in criteria.values())

    model_notes: List[str] = []
    if completed or already_converged:
        model_notes.append("Latest parsed step already satisfies all GEO_OPT criteria.")
        return Estimate(
            status="completed",
            current_step=last.step,
            max_iter=max_iter,
            optimizer=optimizer,
            completed=True,
            eta_seconds_p50=0.0,
            eta_seconds_p90=0.0,
            eta_seconds_point=0.0,
            remaining_steps_p50=0,
            remaining_steps_p90=0,
            remaining_steps_point=0,
            remaining_force_evals_p50=0.0,
            remaining_force_evals_p90=0.0,
            remaining_force_evals_point=0.0,
            remaining_scf_steps_p50=0.0,
            remaining_scf_steps_p90=0.0,
            remaining_scf_steps_point=0.0,
            criteria=criteria,
            parser_notes=list(parser_notes),
            model_notes=model_notes,
        )

    trend_fits = build_trend_fits(steps, window_conv, decay, huber_delta)
    time_bundle = build_time_models(steps, trend_fits, window_time, decay, huber_delta)

    if max_iter is None:
        # Soft cap if MAX_ITER cannot be parsed.
        max_iter = last.step + max(200, 5 * max(window_conv, window_time), 2 * last.step)
        model_notes.append(
            "MAX_ITER could not be parsed; using a soft forecast cap. "
            "Pass --max-iter or --inp to tighten ETA."
        )

    max_steps_left = max(0, int(max_iter - last.step))
    if max_steps_left == 0:
        model_notes.append("Current step is already at MAX_ITER; ETA forced to zero.")
        return Estimate(
            status="max_iter_reached",
            current_step=last.step,
            max_iter=max_iter,
            optimizer=optimizer,
            completed=False,
            eta_seconds_p50=0.0,
            eta_seconds_p90=0.0,
            eta_seconds_point=0.0,
            remaining_steps_p50=0,
            remaining_steps_p90=0,
            remaining_steps_point=0,
            remaining_force_evals_p50=0.0,
            remaining_force_evals_p90=0.0,
            remaining_force_evals_point=0.0,
            remaining_scf_steps_p50=0.0,
            remaining_scf_steps_p90=0.0,
            remaining_scf_steps_point=0.0,
            criteria=criteria,
            parser_notes=list(parser_notes),
            model_notes=model_notes,
        )

    trend_params_point = {tf.name: (tf.current_y, tf.slope) for tf in trend_fits}
    nrem_pt, eta_pt, fe_pt, scf_pt = simulate_forecast(
        current_step=last.step,
        max_steps_left=max_steps_left,
        trend_params=trend_params_point,
        time_bundle=time_bundle,
        optimizer=optimizer,
        recent_steps=steps[-max(2, min(window_time, len(steps))):],
        cfg=cfg,
    )

    model_notes.append(f"Time model mode: {time_bundle.fallback_mode}.")
    if optimizer == "LBFGS" and cfg.max_f_per_iter is not None:
        model_notes.append(f"LBFGS MAX_F_PER_ITER cap = {cfg.max_f_per_iter}.")
    elif optimizer in {"LBFGS", "CG"}:
        model_notes.append("Force-evaluation cap inferred from recent history (or input if available).")

    if mc_samples <= 1:
        eta_samples = np.array([eta_pt], dtype=float)
        nrem_samples = np.array([nrem_pt], dtype=int)
        fe_samples = np.array([fe_pt], dtype=float)
        scf_samples = np.array([scf_pt], dtype=float)
    else:
        rng = np.random.default_rng(seed)
        eta_vals: List[float] = []
        nrem_vals: List[int] = []
        fe_vals: List[float] = []
        scf_vals: List[float] = []

        scf_mean = time_bundle.scf_fit.beta if time_bundle.scf_fit is not None else None
        fe_mean = time_bundle.fe_fit.beta if time_bundle.fe_fit is not None else None
        tau_mean = time_bundle.tau_fit.beta if time_bundle.tau_fit is not None else None

        for _ in range(mc_samples):
            trend_params = {}
            for tf in trend_fits:
                mean = np.array([tf.intercept, tf.slope], dtype=float)
                sample = mvn_sample(mean, tf.cov, rng)
                slope = float(sample[1])
                # Keep slope in a physically reasonable band to avoid exploding ETA due to tiny covariance artifacts.
                slope = min(max(slope, -5.0), 2.0)
                trend_params[tf.name] = (tf.current_y, slope)

            scf_beta = mvn_sample(scf_mean, time_bundle.scf_fit.cov, rng) if (scf_mean is not None and time_bundle.scf_fit is not None) else None
            fe_beta = mvn_sample(fe_mean, time_bundle.fe_fit.cov, rng) if (fe_mean is not None and time_bundle.fe_fit is not None) else None
            tau_beta = mvn_sample(tau_mean, time_bundle.tau_fit.cov, rng) if (tau_mean is not None and time_bundle.tau_fit is not None) else None

            nrem_i, eta_i, fe_i, scf_i = simulate_forecast(
                current_step=last.step,
                max_steps_left=max_steps_left,
                trend_params=trend_params,
                time_bundle=time_bundle,
                optimizer=optimizer,
                recent_steps=steps[-max(2, min(window_time, len(steps))):],
                cfg=cfg,
                scf_beta=scf_beta,
                fe_beta=fe_beta,
                tau_beta=tau_beta,
            )
            eta_vals.append(max(0.0, eta_i))
            nrem_vals.append(max(0, int(nrem_i)))
            fe_vals.append(max(0.0, fe_i))
            scf_vals.append(max(0.0, scf_i))

        eta_samples = np.asarray(eta_vals, dtype=float)
        nrem_samples = np.asarray(nrem_vals, dtype=int)
        fe_samples = np.asarray(fe_vals, dtype=float)
        scf_samples = np.asarray(scf_vals, dtype=float)

    return Estimate(
        status="running",
        current_step=last.step,
        max_iter=max_iter,
        optimizer=optimizer,
        completed=False,
        eta_seconds_p50=float(np.quantile(eta_samples, 0.50)),
        eta_seconds_p90=float(np.quantile(eta_samples, 0.90)),
        eta_seconds_point=float(eta_pt),
        remaining_steps_p50=int(np.quantile(nrem_samples, 0.50)),
        remaining_steps_p90=int(np.quantile(nrem_samples, 0.90)),
        remaining_steps_point=int(nrem_pt),
        remaining_force_evals_p50=float(np.quantile(fe_samples, 0.50)),
        remaining_force_evals_p90=float(np.quantile(fe_samples, 0.90)),
        remaining_force_evals_point=float(fe_pt),
        remaining_scf_steps_p50=float(np.quantile(scf_samples, 0.50)),
        remaining_scf_steps_p90=float(np.quantile(scf_samples, 0.90)),
        remaining_scf_steps_point=float(scf_pt),
        criteria=criteria,
        parser_notes=list(parser_notes),
        model_notes=model_notes,
    )


# ------------------------------- Rendering ---------------------------------- #

def load_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def merge_config(base: ParsedConfig, override: ParsedConfig) -> ParsedConfig:
    out = ParsedConfig(**asdict(base))
    for field in dataclasses.fields(ParsedConfig):
        value = getattr(override, field.name)
        if value is not None:
            setattr(out, field.name, value)
    return out


def build_config(log_text: str, inp_text: Optional[str], args: argparse.Namespace) -> ParsedConfig:
    cfg = parse_input_like_text(log_text)
    if inp_text:
        cfg = merge_config(cfg, parse_input_like_text(inp_text))
    if args.max_iter is not None:
        cfg.max_iter = int(args.max_iter)
    if args.optimizer is not None:
        cfg.optimizer = args.optimizer.upper()
    if args.max_f_per_iter is not None:
        cfg.max_f_per_iter = int(args.max_f_per_iter)
    return cfg


def estimate_from_paths(args: argparse.Namespace) -> Estimate:
    log_text = load_text(Path(args.log))
    inp_text = load_text(Path(args.inp)) if args.inp else None
    cfg = build_config(log_text, inp_text, args)
    steps, completed, parser_notes = parse_geo_steps_from_log(log_text)
    if not steps:
        raise RuntimeError("No complete GEO_OPT steps could be parsed from the log.")
    return estimate_eta(
        steps=steps,
        cfg=cfg,
        completed=completed,
        parser_notes=parser_notes,
        window_conv=args.window_conv,
        window_time=args.window_time,
        decay=args.decay,
        huber_delta=args.huber_delta,
        mc_samples=args.mc_samples,
        seed=args.seed,
        force_max_iter=args.max_iter,
    )


def render_text_report(est: Estimate) -> str:
    lines: List[str] = []
    lines.append("CP2K GEO_OPT ETA")
    lines.append("=" * 60)
    lines.append(f"Status               : {est.status}")
    lines.append(f"Current step         : {est.current_step}")
    lines.append(f"MAX_ITER             : {est.max_iter if est.max_iter is not None else 'NA'}")
    lines.append(f"Optimizer            : {est.optimizer or 'NA'}")
    lines.append("")

    lines.append("Remaining work")
    lines.append("-" * 60)
    lines.append(f"ETA (point)          : {fmt_seconds(est.eta_seconds_point)}")
    lines.append(f"ETA P50 / P90        : {fmt_seconds(est.eta_seconds_p50)} / {fmt_seconds(est.eta_seconds_p90)}")
    lines.append(f"Geom steps (point)   : {est.remaining_steps_point}")
    lines.append(f"Geom steps P50 / P90 : {est.remaining_steps_p50} / {est.remaining_steps_p90}")
    lines.append(f"Force evals (point)  : {est.remaining_force_evals_point:.1f}")
    lines.append(f"Force evals P50/P90  : {est.remaining_force_evals_p50:.1f} / {est.remaining_force_evals_p90:.1f}")
    lines.append(f"SCF steps (point)    : {est.remaining_scf_steps_point:.1f}")
    lines.append(f"SCF steps P50 / P90  : {est.remaining_scf_steps_p50:.1f} / {est.remaining_scf_steps_p90:.1f}")
    lines.append("")

    lines.append("Latest convergence snapshot")
    lines.append("-" * 60)
    for name in ("MAX_DR", "RMS_DR", "MAX_FORCE", "RMS_FORCE"):
        info = est.criteria[name]
        lines.append(
            f"{name:<10} value={info['value']:.10g}  limit={info['limit']:.10g}  "
            f"ratio={info['ratio']:.4g}  log_gap={info['log_gap']:.4g}"
        )

    if est.parser_notes or est.model_notes:
        lines.append("")
        lines.append("Notes")
        lines.append("-" * 60)
        for note in est.parser_notes:
            lines.append(f"[parser] {note}")
        for note in est.model_notes:
            lines.append(f"[model ] {note}")

    return "\n".join(lines)


def render_json_report(est: Estimate) -> str:
    return json.dumps(asdict(est), indent=2, ensure_ascii=False)


# ------------------------------- CLI entry ---------------------------------- #

def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Estimate remaining work and ETA for a CP2K GEO_OPT run from stdout."
    )
    p.add_argument("log", help="CP2K stdout log file")
    p.add_argument("--inp", help="Optional original CP2K input file (helps parse MAX_ITER / LBFGS caps)")
    p.add_argument("--max-iter", type=int, help="Override MAX_ITER")
    p.add_argument("--optimizer", choices=["BFGS", "LBFGS", "CG"], help="Override optimizer")
    p.add_argument("--max-f-per-iter", type=int, help="Override LBFGS MAX_F_PER_ITER")
    p.add_argument("--window-conv", type=int, default=8, help="Convergence trend window size (default: 8)")
    p.add_argument("--window-time", type=int, default=6, help="Time model window size (default: 6)")
    p.add_argument("--decay", type=float, default=0.75, help="Exponential forgetting factor (default: 0.75)")
    p.add_argument("--huber-delta", type=float, default=1.5, help="Huber delta for robust regression (default: 1.5)")
    p.add_argument("--mc-samples", type=int, default=200, help="Monte Carlo samples for P50/P90 (default: 200)")
    p.add_argument("--seed", type=int, default=7, help="Random seed for Monte Carlo sampling")
    p.add_argument("--json", action="store_true", help="Emit JSON instead of text")
    p.add_argument("--watch", action="store_true", help="Refresh the ETA as the log grows")
    p.add_argument("--interval", type=float, default=15.0, help="Refresh interval in seconds for --watch (default: 15)")
    return p.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)

    def run_once() -> str:
        est = estimate_from_paths(args)
        return render_json_report(est) if args.json else render_text_report(est)

    if not args.watch:
        try:
            print(run_once())
            return 0
        except Exception as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

    try:
        while True:
            try:
                output = run_once()
            except Exception as exc:
                output = f"ERROR: {exc}"
            if sys.stdout.isatty() and not args.json:
                os.system("clear")
            print(output, flush=True)
            _time.sleep(max(0.2, args.interval))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
