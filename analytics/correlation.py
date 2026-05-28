from typing import Dict, List

import pandas as pd


def calculate_correlation_summary(frame: pd.DataFrame) -> Dict[str, object]:
    numeric_columns = []
    converted = {}
    for column in frame.columns:
        series = pd.to_numeric(frame[column].astype(str).replace("", pd.NA), errors="coerce")
        if series.notna().sum() / max(len(series), 1) >= 0.7:
            numeric_columns.append(column)
            converted[column] = series

    numeric_frame = pd.DataFrame(converted)
    if numeric_frame.empty or len(numeric_frame.columns) < 2:
        return {
            "correlation_matrix": pd.DataFrame(),
            "covariance_matrix": pd.DataFrame(),
            "strong_correlations": [],
        }

    correlation_matrix = numeric_frame.corr()
    covariance_matrix = numeric_frame.cov()
    strong_pairs = []
    for i, column in enumerate(correlation_matrix.columns):
        for j, target in enumerate(correlation_matrix.columns):
            if i >= j:
                continue
            value = correlation_matrix.loc[column, target]
            if abs(value) >= 0.7:
                strong_pairs.append(
                    {
                        "column_a": column,
                        "column_b": target,
                        "correlation": round(float(value), 3),
                        "relationship": "positive" if value > 0 else "negative",
                    }
                )
    return {
        "correlation_matrix": correlation_matrix,
        "covariance_matrix": covariance_matrix,
        "strong_correlations": strong_pairs,
    }
