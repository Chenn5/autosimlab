from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Any, Mapping, Sequence


@dataclass(slots=True)
class GeoOptEtaEstimate:
    available: bool
    current_step: int | None
    remaining_steps: float | None
    estimated_remaining_seconds: float | None
    estimated_total_runtime_seconds: float | None
    remaining_force_evals: float | None
    remaining_scf_steps: float | None
    average_step_seconds: float | None
    elapsed_step_seconds: float | None
    eta_model: str | None
    eta_confidence: str | None


def estimate_geo_opt_eta(
    steps: Sequence[Mapping[str, Any]],
    *,
    max_iter: int | None,
    optimizer: str | None = None,
    max_f_per_iter: int | None = None,
    window_conv: int = 8,
    window_time: int = 6,
    decay: float = 0.75,
    huber_delta: float = 1.5,
) -> GeoOptEtaEstimate:
    samples = [_normalize_step(step) for step in steps]
    samples = [step for step in samples if step is not None]
    if not samples:
        return GeoOptEtaEstimate(
            available=False,
            current_step=None,
            remaining_steps=None,
            estimated_remaining_seconds=None,
            estimated_total_runtime_seconds=None,
            remaining_force_evals=None,
            remaining_scf_steps=None,
            average_step_seconds=None,
            elapsed_step_seconds=None,
            eta_model=None,
            eta_confidence=None,
        )

    latest = samples[-1]
    current_step = int(latest["step_number"])
    resolved_optimizer = str(optimizer or latest.get("opt_method") or "").strip().upper() or None
    wall_times = [float(step["used_time"]) for step in samples if _safe_float(step.get("used_time")) is not None and float(step["used_time"]) > 0.0]
    average_step_seconds = statistics.mean(wall_times) if wall_times else None
    elapsed_step_seconds = sum(wall_times) if wall_times else None

    criteria = {
        "max_displacement": _criterion_log_gap(latest, "max_displacement", "max_displacement_limit"),
        "rms_displacement": _criterion_log_gap(latest, "rms_displacement", "rms_displacement_limit"),
        "max_gradient": _criterion_log_gap(latest, "max_gradient", "max_gradient_limit"),
        "rms_gradient": _criterion_log_gap(latest, "rms_gradient", "rms_gradient_limit"),
    }
    if all(value <= 0.0 for value in criteria.values()):
        return GeoOptEtaEstimate(
            available=True,
            current_step=current_step,
            remaining_steps=0.0,
            estimated_remaining_seconds=0.0,
            estimated_total_runtime_seconds=elapsed_step_seconds,
            remaining_force_evals=0.0,
            remaining_scf_steps=0.0,
            average_step_seconds=average_step_seconds,
            elapsed_step_seconds=elapsed_step_seconds,
            eta_model="geoopt_dual_layer_complete",
            eta_confidence=_eta_confidence(len(samples), model_mode="complete"),
        )

    if max_iter is None:
        soft_cap = current_step + max(40, current_step, window_conv * 4, window_time * 4)
        max_steps_left = max(soft_cap - current_step, 0)
    else:
        max_steps_left = max(int(max_iter) - current_step, 0)
    if max_steps_left <= 0:
        return GeoOptEtaEstimate(
            available=True,
            current_step=current_step,
            remaining_steps=0.0,
            estimated_remaining_seconds=0.0,
            estimated_total_runtime_seconds=elapsed_step_seconds,
            remaining_force_evals=0.0,
            remaining_scf_steps=0.0,
            average_step_seconds=average_step_seconds,
            elapsed_step_seconds=elapsed_step_seconds,
            eta_model="geoopt_dual_layer_max_iter",
            eta_confidence=_eta_confidence(len(samples), model_mode="max_iter"),
        )

    recent_conv = list(samples[-max(2, min(window_conv, len(samples))):])
    conv_weights = _decay_weights([int(step["step_number"]) for step in recent_conv], decay)
    trend_models: dict[str, tuple[float, float | None]] = {}
    remaining_candidates: list[int] = []
    bmin = 0.03
    for name, value_key, limit_key in (
        ("max_displacement", "max_displacement", "max_displacement_limit"),
        ("rms_displacement", "rms_displacement", "rms_displacement_limit"),
        ("max_gradient", "max_gradient", "max_gradient_limit"),
        ("rms_gradient", "rms_gradient", "rms_gradient_limit"),
    ):
        ys = [_criterion_log_gap(step, value_key, limit_key) for step in recent_conv]
        rows = [[1.0, float(step["step_number"])] for step in recent_conv]
        beta = _robust_weighted_fit(rows, ys, conv_weights, huber_delta=huber_delta)
        slope = beta[1] if beta is not None and len(beta) >= 2 else None
        current_y = criteria[name]
        trend_models[name] = (current_y, slope)
        if current_y <= 0.0:
            remaining_candidates.append(0)
        elif slope is not None and slope < -bmin:
            remaining_candidates.append(int(math.ceil(current_y / (-slope))))
        else:
            remaining_candidates.append(max_steps_left)
    remaining_steps = min(max_steps_left, max(remaining_candidates) if remaining_candidates else max_steps_left)
    if remaining_steps <= 0:
        return GeoOptEtaEstimate(
            available=True,
            current_step=current_step,
            remaining_steps=0.0,
            estimated_remaining_seconds=0.0,
            estimated_total_runtime_seconds=elapsed_step_seconds,
            remaining_force_evals=0.0,
            remaining_scf_steps=0.0,
            average_step_seconds=average_step_seconds,
            elapsed_step_seconds=elapsed_step_seconds,
            eta_model="geoopt_dual_layer_zero",
            eta_confidence=_eta_confidence(len(samples), model_mode="zero"),
        )

    recent_time = list(samples[-max(2, min(window_time, len(samples))):])
    time_weights = _decay_weights([int(step["step_number"]) for step in recent_time], decay)
    difficulty = [_step_difficulty(step) for step in recent_time]
    scf_hist = [max(0.0, float(step["scf_inner_steps"])) for step in recent_time]
    fe_hist = [max(1.0, float(step["force_evals"])) for step in recent_time]
    outer_hist = [max(0.0, float(step["outer_scf_iters"])) for step in recent_time]
    tau_hist = [max(0.0, float(step["used_time"])) for step in recent_time]

    scf_fit = _robust_weighted_fit(
        [[1.0, d] for d in difficulty],
        scf_hist,
        time_weights,
        huber_delta=huber_delta,
    ) if len(recent_time) >= 3 and any(value > 0.0 for value in scf_hist) else None
    fe_fit = _robust_weighted_fit(
        [[1.0, d] for d in difficulty],
        fe_hist,
        time_weights,
        huber_delta=huber_delta,
    ) if len(recent_time) >= 3 else None

    tau_fit = None
    tau_mode = "ewma"
    if len(recent_time) >= 4:
        tau_fit = _robust_weighted_fit(
            [[1.0, s, o, f] for s, o, f in zip(scf_hist, outer_hist, fe_hist)],
            tau_hist,
            time_weights,
            huber_delta=huber_delta,
        )
        if tau_fit is not None:
            tau_mode = "full"
    if tau_fit is None and len(recent_time) >= 3:
        tau_fit = _robust_weighted_fit(
            [[1.0, d, f] for d, f in zip(difficulty, fe_hist)],
            tau_hist,
            time_weights,
            huber_delta=huber_delta,
        )
        if tau_fit is not None:
            tau_mode = "difficulty"

    o_hat = _ewma(outer_hist, alpha=0.55, default=0.0)
    tau_floor = _quantile(tau_hist, 0.10, default=min(tau_hist) if tau_hist else 0.0)
    fallback_tau = _ewma(tau_hist, alpha=0.60, default=statistics.median(tau_hist) if tau_hist else 0.0)
    recent_scf_baseline = _ewma([value for value in scf_hist if value > 0.0], alpha=0.60, default=1.0)
    recent_fe_baseline = _ewma(fe_hist, alpha=0.60, default=1.0)
    fe_upper = _infer_force_eval_upper(resolved_optimizer, recent_time, max_f_per_iter=max_f_per_iter)
    reject_ewma = _ewma([max(float(step["force_evals"]) - 1.0, 0.0) for step in recent_time], alpha=0.55, default=0.0)
    difficulty_cap = max(1.0, max(difficulty) if difficulty else 0.0, max(criteria.values()))
    difficulty_cap *= 3.0

    eta_seconds = 0.0
    remaining_force_evals = 0.0
    remaining_scf_steps = 0.0
    current_difficulty = max(criteria.values())
    for future_index in range(1, remaining_steps + 1):
        future_gaps: list[float] = []
        for current_y, slope in trend_models.values():
            if current_y <= 0.0:
                future_gaps.append(0.0)
                continue
            projected = current_y + ((slope or 0.0) * future_index)
            future_gaps.append(max(0.0, min(projected, difficulty_cap)))
        future_difficulty = max(future_gaps) if future_gaps else 0.0
        if scf_fit is not None and len(scf_fit) >= 2:
            scf_hat = max(1.0, _predict(scf_fit, [1.0, future_difficulty]))
        else:
            taper = 0.85 + 0.15 * (future_difficulty / max(current_difficulty, 1.0))
            scf_hat = max(1.0, recent_scf_baseline * taper)
        if resolved_optimizer == "BFGS":
            fe_hat = max(1.0, 1.0 + reject_ewma)
        elif fe_fit is not None and len(fe_fit) >= 2:
            fe_hat = float(_clip_int(_predict(fe_fit, [1.0, future_difficulty]), 1, fe_upper))
        else:
            fe_hat = float(_clip_int(recent_fe_baseline, 1, fe_upper))

        if tau_fit is not None and tau_mode == "full" and len(tau_fit) >= 4:
            tau_hat = _predict(tau_fit, [1.0, scf_hat, o_hat, fe_hat])
        elif tau_fit is not None and tau_mode == "difficulty" and len(tau_fit) >= 3:
            tau_hat = _predict(tau_fit, [1.0, future_difficulty, fe_hat])
        else:
            tau_hat = fallback_tau
        tau_hat = max(tau_floor, tau_hat)

        eta_seconds += tau_hat
        remaining_force_evals += fe_hat
        remaining_scf_steps += scf_hat

    total_runtime = (elapsed_step_seconds + eta_seconds) if elapsed_step_seconds is not None else None
    return GeoOptEtaEstimate(
        available=True,
        current_step=current_step,
        remaining_steps=float(remaining_steps),
        estimated_remaining_seconds=float(eta_seconds),
        estimated_total_runtime_seconds=float(total_runtime) if total_runtime is not None else None,
        remaining_force_evals=float(remaining_force_evals),
        remaining_scf_steps=float(remaining_scf_steps),
        average_step_seconds=average_step_seconds,
        elapsed_step_seconds=elapsed_step_seconds,
        eta_model=f"geoopt_dual_layer_{tau_mode}",
        eta_confidence=_eta_confidence(len(samples), model_mode=tau_mode),
    )


def _normalize_step(step: Mapping[str, Any]) -> dict[str, float | str] | None:
    step_number = _safe_int(step.get("step_number"))
    used_time = _safe_float(step.get("used_time") if step.get("used_time") is not None else step.get("wall_time"))
    payload = {
        "step_number": float(step_number),
        "used_time": used_time,
        "force_evals": float(max(1, _safe_int(step.get("force_evals")) or 1)),
        "scf_inner_steps": float(max(0, _safe_int(step.get("scf_inner_steps")) or 0)),
        "outer_scf_iters": float(max(0, _safe_int(step.get("outer_scf_iters")) or 0)),
        "max_displacement": _safe_float(step.get("max_displacement")),
        "rms_displacement": _safe_float(step.get("rms_displacement")),
        "max_gradient": _safe_float(step.get("max_gradient")),
        "rms_gradient": _safe_float(step.get("rms_gradient")),
        "max_displacement_limit": _safe_float(step.get("max_displacement_limit")),
        "rms_displacement_limit": _safe_float(step.get("rms_displacement_limit")),
        "max_gradient_limit": _safe_float(step.get("max_gradient_limit")),
        "rms_gradient_limit": _safe_float(step.get("rms_gradient_limit")),
        "opt_method": str(step.get("opt_method") or "").strip(),
    }
    if step_number <= 0:
        return None
    required = (
        payload["used_time"],
        payload["max_displacement"],
        payload["rms_displacement"],
        payload["max_gradient"],
        payload["rms_gradient"],
        payload["max_displacement_limit"],
        payload["rms_displacement_limit"],
        payload["max_gradient_limit"],
        payload["rms_gradient_limit"],
    )
    if any(value is None for value in required):
        return None
    return payload


def _criterion_log_gap(step: Mapping[str, Any], value_key: str, limit_key: str) -> float:
    value = _safe_float(step.get(value_key))
    limit = _safe_float(step.get(limit_key))
    if value is None or limit is None or limit <= 0.0 or value <= 0.0:
        return 0.0
    return math.log(max(value / limit, 1.0))


def _step_difficulty(step: Mapping[str, Any]) -> float:
    return max(
        _criterion_log_gap(step, "max_displacement", "max_displacement_limit"),
        _criterion_log_gap(step, "rms_displacement", "rms_displacement_limit"),
        _criterion_log_gap(step, "max_gradient", "max_gradient_limit"),
        _criterion_log_gap(step, "rms_gradient", "rms_gradient_limit"),
    )


def _infer_force_eval_upper(
    optimizer: str | None,
    recent_steps: Sequence[Mapping[str, Any]],
    *,
    max_f_per_iter: int | None,
) -> int:
    history = [max(1, _safe_int(step.get("force_evals")) or 1) for step in recent_steps]
    history_upper = max(history) if history else 1
    q90 = int(math.ceil(_quantile(history, 0.90, default=float(history_upper))))
    if optimizer == "LBFGS" and max_f_per_iter is not None and max_f_per_iter > 0:
        return max(1, int(max_f_per_iter))
    return max(1, history_upper, q90)


def _eta_confidence(sample_count: int, *, model_mode: str) -> str:
    if model_mode in {"complete", "max_iter", "zero"}:
        return "high"
    if sample_count < 4 or model_mode == "ewma":
        return "low"
    if sample_count < 6 or model_mode == "difficulty":
        return "medium"
    return "high"


def _predict(beta: Sequence[float], row: Sequence[float]) -> float:
    return sum(float(coeff) * float(value) for coeff, value in zip(beta, row))


def _clip_int(value: float, low: int, high: int) -> int:
    return int(min(max(int(round(value)), low), high))


def _decay_weights(steps: Sequence[int], decay: float) -> list[float]:
    if not steps:
        return []
    maximum = max(steps)
    return [float(decay) ** float(maximum - step) for step in steps]


def _ewma(values: Sequence[float], *, alpha: float, default: float) -> float:
    finite = [float(value) for value in values if value is not None and math.isfinite(float(value))]
    if not finite:
        return float(default)
    acc = finite[0]
    for value in finite[1:]:
        acc = alpha * value + (1.0 - alpha) * acc
    return float(acc)


def _quantile(values: Sequence[float], q: float, *, default: float) -> float:
    finite = sorted(float(value) for value in values if value is not None and math.isfinite(float(value)))
    if not finite:
        return float(default)
    if len(finite) == 1:
        return finite[0]
    index = max(0.0, min(float(q), 1.0)) * float(len(finite) - 1)
    lower = int(math.floor(index))
    upper = int(math.ceil(index))
    if lower == upper:
        return finite[lower]
    fraction = index - lower
    return finite[lower] * (1.0 - fraction) + finite[upper] * fraction


def _robust_weighted_fit(
    rows: Sequence[Sequence[float]],
    targets: Sequence[float],
    base_weights: Sequence[float],
    *,
    huber_delta: float,
    max_iter: int = 10,
    tol: float = 1.0e-8,
) -> list[float] | None:
    if len(rows) != len(targets) or not rows:
        return None
    weights = [max(float(weight), 1.0e-12) for weight in base_weights]
    beta = _weighted_least_squares(rows, targets, weights)
    if beta is None:
        return None
    for _ in range(max_iter):
        residuals = [
            float(target) - _predict(beta, row)
            for row, target in zip(rows, targets)
        ]
        scale = _robust_scale(residuals)
        if scale <= 1.0e-12:
            break
        next_weights = []
        for base_weight, residual in zip(base_weights, residuals):
            scaled = abs(residual) / scale
            huber = 1.0 if scaled <= huber_delta else (huber_delta / scaled)
            next_weights.append(max(float(base_weight), 1.0e-12) * huber)
        next_beta = _weighted_least_squares(rows, targets, next_weights)
        if next_beta is None:
            break
        distance = math.sqrt(sum((new - old) ** 2 for new, old in zip(next_beta, beta)))
        beta = next_beta
        weights = next_weights
        if distance <= tol * (1.0 + math.sqrt(sum(value * value for value in beta))):
            break
    return beta


def _weighted_least_squares(
    rows: Sequence[Sequence[float]],
    targets: Sequence[float],
    weights: Sequence[float],
) -> list[float] | None:
    if not rows:
        return None
    width = len(rows[0])
    if width == 0:
        return None
    normal = [[0.0 for _ in range(width)] for _ in range(width)]
    rhs = [0.0 for _ in range(width)]
    for row, target, weight in zip(rows, targets, weights):
        if len(row) != width:
            return None
        w = max(float(weight), 1.0e-12)
        for i in range(width):
            rhs[i] += w * float(row[i]) * float(target)
            for j in range(width):
                normal[i][j] += w * float(row[i]) * float(row[j])
    return _solve_linear_system(normal, rhs)


def _solve_linear_system(matrix: Sequence[Sequence[float]], rhs: Sequence[float]) -> list[float] | None:
    size = len(matrix)
    augmented = [list(map(float, row)) + [float(rhs[index])] for index, row in enumerate(matrix)]
    for col in range(size):
        pivot_row = max(range(col, size), key=lambda row: abs(augmented[row][col]))
        pivot = augmented[pivot_row][col]
        if abs(pivot) <= 1.0e-12:
            return None
        if pivot_row != col:
            augmented[col], augmented[pivot_row] = augmented[pivot_row], augmented[col]
        pivot = augmented[col][col]
        for j in range(col, size + 1):
            augmented[col][j] /= pivot
        for row in range(size):
            if row == col:
                continue
            factor = augmented[row][col]
            if factor == 0.0:
                continue
            for j in range(col, size + 1):
                augmented[row][j] -= factor * augmented[col][j]
    return [augmented[row][size] for row in range(size)]


def _robust_scale(values: Sequence[float]) -> float:
    finite = [float(value) for value in values if value is not None and math.isfinite(float(value))]
    if not finite:
        return 1.0
    median = statistics.median(finite)
    deviations = [abs(value - median) for value in finite]
    mad = statistics.median(deviations)
    if mad > 1.0e-12:
        return 1.4826 * mad
    rms = math.sqrt(sum(value * value for value in finite) / max(len(finite), 1))
    return max(rms, 1.0e-6)


def _safe_float(value: Any) -> float | None:
    try:
        return float(str(value).replace("D", "E").replace("d", "e"))
    except Exception:
        return None


def _safe_int(value: Any) -> int:
    try:
        return int(float(str(value).replace("D", "E").replace("d", "e")))
    except Exception:
        return 0
