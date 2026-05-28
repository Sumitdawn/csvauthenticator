from typing import Dict, List

import numpy as np
import pandas as pd


def generate_numeric_profile(frame: pd.DataFrame) -> pd.DataFrame:
    numeric_columns = []
    converted = {}
    for column in frame.columns:
        series = pd.to_numeric(frame[column].astype(str).replace("", pd.NA), errors="coerce")
        valid_ratio = series.notna().mean()
        if valid_ratio >= 0.75:
            numeric_columns.append(column)
            converted[column] = series

    if not numeric_columns:
        return pd.DataFrame(
            columns=["column", "count", "mean", "median", "std", "min", "25%", "50%", "75%", "max"]
        )

    numeric_frame = pd.DataFrame(converted)
    summary = numeric_frame.describe().transpose().reset_index()
    summary = summary.rename(columns={
        "index": "column",
        "50%": "median",
        "25%": "25%",
        "75%": "75%",
    })

    if "50%" not in summary.columns:
        summary["50%"] = summary["median"]

    summary = summary[["column", "count", "mean", "median", "std", "min", "25%", "50%", "75%", "max"]]
    summary["median"] = summary["median"].fillna(summary["50%"].astype(float))
    return summary


def generate_categorical_profile(frame: pd.DataFrame) -> List[Dict[str, object]]:
    profile = []
    for column in frame.columns:
        series = frame[column].astype(str).fillna("")
        unique_count = series.nunique(dropna=True)
        value_counts = series.value_counts(dropna=True).head(5)
        profile.append(
            {
                "column": column,
                "data_type": str(frame[column].dtype),
                "unique_count": int(unique_count),
                "top_values": value_counts.to_dict(),
                "missing_count": int(series.eq("").sum()),
                "missing_ratio": round(series.eq("").mean() * 100.0, 2),
            }
        )
    return profile


def generate_eda_summary(frame: pd.DataFrame) -> Dict[str, object]:
    total_rows, total_columns = frame.shape
    numeric_profile = generate_numeric_profile(frame)
    categorical_profile = generate_categorical_profile(frame.select_dtypes(exclude=["number"]))
    numeric_columns = len(frame.select_dtypes(include=["number"]).columns)
    categorical_columns = len(frame.select_dtypes(exclude=["number"]).columns)
    memory_bytes = frame.memory_usage(deep=True).sum()
    return {
        "row_count": int(total_rows),
        "column_count": int(total_columns),
        "numeric_columns": numeric_columns,
        "categorical_columns": categorical_columns,
        "memory_usage_bytes": int(memory_bytes),
        "numeric_profile": numeric_profile,
        "categorical_profile": categorical_profile,
    }
