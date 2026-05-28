from typing import Dict


def calculate_quality_score(metrics: Dict[str, float]) -> float:
    score = 100.0
    score -= min(metrics.get("missing_ratio", 0.0) * 45.0, 45.0)
    score -= min(metrics.get("duplicate_ratio", 0.0) * 30.0, 30.0)
    score -= min(metrics.get("invalid_ratio", 0.0) * 45.0, 45.0)
    consistency_penalty = (1.0 - metrics.get("consistency_score", 1.0)) * 20.0
    score -= min(consistency_penalty, 20.0)
    return max(round(score, 2), 0.0)
