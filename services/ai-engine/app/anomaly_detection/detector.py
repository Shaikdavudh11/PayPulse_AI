"""Statistical and Scikit-learn IsolationForest anomaly detection engine."""

from datetime import datetime, timezone
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from app.models.ai import (
    AnomalyDetectResponse,
    MetricDeviation,
    TelemetryObservation,
)

# 8 core signals specified for payment & infra reliability
MONITORED_FEATURES: tuple[tuple[str, str], ...] = (
    ("failure_rate", "high"),
    ("transaction_volume", "both"),
    ("avg_latency_ms", "high"),
    ("p95_latency_ms", "high"),
    ("timeout_rate", "high"),
    ("error_rate", "high"),
    ("availability", "low"),
    ("db_connection_utilization", "high"),
)

# Minimum floor standard deviations to avoid divide-by-zero on low-variance baselines
MIN_STD_FLOOR: dict[str, float] = {
    "failure_rate": 0.008,
    "transaction_volume": 8.0,
    "avg_latency_ms": 18.0,
    "p95_latency_ms": 35.0,
    "timeout_rate": 0.004,
    "error_rate": 0.008,
    "availability": 0.015,
    "db_connection_utilization": 0.06,
}


def _default_normal_baseline(n_samples: int = 40) -> list[TelemetryObservation]:
    """Deterministic normal-operation baseline distribution for cold-start calibration."""
    rng = np.random.default_rng(seed=42)
    samples: list[TelemetryObservation] = []
    for _ in range(n_samples):
        failure = float(np.clip(rng.normal(0.012, 0.005), 0.0, 0.04))
        timeout = float(np.clip(rng.normal(0.003, 0.002), 0.0, 0.015))
        avg_lat = float(np.clip(rng.normal(58.0, 14.0), 25.0, 115.0))
        p95_lat = float(np.clip(avg_lat * rng.uniform(1.6, 2.2), 50.0, 210.0))
        db_util = float(np.clip(rng.normal(0.32, 0.05), 0.15, 0.50))
        avail = float(np.clip(rng.normal(0.998, 0.002), 0.985, 1.0))
        vol = int(np.clip(rng.normal(25, 6), 8, 60))
        samples.append(
            TelemetryObservation(
                failure_rate=failure,
                transaction_volume=vol,
                avg_latency_ms=avg_lat,
                p95_latency_ms=p95_lat,
                timeout_rate=timeout,
                error_rate=failure,
                availability=avail,
                db_connection_utilization=db_util,
                cpu_utilization=float(np.clip(rng.normal(0.28, 0.05), 0.12, 0.50)),
                memory_utilization=float(np.clip(rng.normal(0.41, 0.04), 0.25, 0.58)),
            )
        )
    return samples


class AnomalyDetector:
    """Combines Scikit-learn IsolationForest with directional Z-score baseline checks."""

    def __init__(self, contamination: float = 0.05, zscore_threshold: float = 2.5) -> None:
        self._contamination = contamination
        self._zscore_threshold = zscore_threshold
        self._default_baseline = _default_normal_baseline(40)

    @staticmethod
    def _to_vector(obs: TelemetryObservation) -> list[float]:
        return [float(getattr(obs, name)) for name, _ in MONITORED_FEATURES]

    def detect(
        self,
        service_name: str,
        current: TelemetryObservation,
        baseline: list[TelemetryObservation] | None = None,
    ) -> AnomalyDetectResponse:
        """Compare `current` observation against historical baseline using ML + Z-scores."""
        baseline_data = list(baseline) if baseline and len(baseline) >= 10 else self._default_baseline
        matrix = np.array([self._to_vector(obs) for obs in baseline_data], dtype=float)
        current_vec = np.array([self._to_vector(current)], dtype=float)

        # 1. Scikit-learn StandardScaler + IsolationForest
        scaler = StandardScaler()
        scaled_baseline = scaler.fit_transform(matrix)
        scaled_current = scaler.transform(current_vec)

        iso = IsolationForest(
            n_estimators=100,
            contamination=self._contamination,
            random_state=42,
        )
        iso.fit(scaled_baseline)
        # decision_function > 0 means inlier, < 0 means outlier
        decision = float(iso.decision_function(scaled_current)[0])
        is_ml_outlier = int(iso.predict(scaled_current)[0]) == -1
        # Map decision_function roughly into [0, 1] where higher = more anomalous
        ml_anomaly_score = float(np.clip(0.5 - decision * 1.6, 0.0, 1.0))

        # 2. Directional Z-score comparison across all 8 signals
        deviations: list[MetricDeviation] = []
        breached_metrics: list[str] = []
        max_z = 0.0

        for idx, (metric_name, direction) in enumerate(MONITORED_FEATURES):
            col = matrix[:, idx]
            mean = float(np.mean(col))
            std = max(float(np.std(col)), MIN_STD_FLOOR[metric_name])
            curr_val = float(current_vec[0, idx])
            raw_z = (curr_val - mean) / std

            if direction == "high":
                directional_z = max(0.0, raw_z)
            elif direction == "low":
                directional_z = max(0.0, -raw_z)
            else:
                directional_z = abs(raw_z)

            is_breached = directional_z >= self._zscore_threshold
            if is_breached:
                breached_metrics.append(metric_name)
            max_z = max(max_z, directional_z)

            deviations.append(
                MetricDeviation(
                    metric=metric_name,
                    current_value=round(curr_val, 4),
                    baseline_mean=round(mean, 4),
                    baseline_std=round(std, 4),
                    z_score=round(directional_z, 2),
                    is_anomalous=is_breached,
                )
            )

        z_norm_score = float(np.clip(max_z / 8.0, 0.0, 1.0))
        combined_score = round(float(np.clip(0.45 * ml_anomaly_score + 0.55 * z_norm_score, 0.0, 1.0)), 4)

        # Require statistical evidence or ML outlier + meaningful metric shift
        anomaly_detected = bool(
            len(breached_metrics) >= 1 or (is_ml_outlier and max_z >= 1.8)
        )

        # Severity classification based on combined evidence
        if not anomaly_detected:
            severity = "LOW"
        elif (
            current.availability < 0.75
            or current.failure_rate >= 0.15
            or current.db_connection_utilization >= 0.90
            or (len(breached_metrics) >= 4 and max_z >= 5.0)
        ):
            severity = "CRITICAL"
        elif (
            current.failure_rate >= 0.05
            or current.p95_latency_ms >= 900.0
            or len(breached_metrics) >= 3
        ):
            severity = "HIGH"
        else:
            severity = "MEDIUM"

        return AnomalyDetectResponse(
            service_name=service_name,
            anomaly_detected=anomaly_detected,
            anomaly_score=combined_score,
            ml_isolation_score=round(ml_anomaly_score, 4),
            max_z_score=round(max_z, 2),
            severity=severity,
            breached_metrics=breached_metrics,
            deviations=deviations,
            baseline_sample_count=len(baseline_data),
            evaluated_at=datetime.now(timezone.utc),
        )
