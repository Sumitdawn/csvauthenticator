import re
from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd
from dateutil.parser import parse as parse_date

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_PATTERN = re.compile(r"^\+?[0-9\s\-\(\)]{6,25}$")
ID_PATTERN = re.compile(r"^[A-Za-z0-9_\-]+$")
CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F]")


def _is_int(value: str) -> bool:
    try:
        int(value)
        return True
    except Exception:
        return False


def _is_float(value: str) -> bool:
    try:
        float(value)
        return True
    except Exception:
        return False


def _is_date(value: str) -> bool:
    try:
        parse_date(value, fuzzy=False)
        return True
    except Exception:
        return False


def _normalize_value(value: Any) -> str:
    if pd.isna(value):
        return ""
    return str(value).strip()


def _detect_type(values: List[str]) -> str:
    non_empty = [value for value in values if value != ""]
    if not non_empty:
        return "empty"

    sample = non_empty[:500]
    counts = Counter()

    for value in sample:
        low = value.lower()
        if low in {"true", "false", "yes", "no", "0", "1"}:
            counts["boolean"] += 1
        if EMAIL_PATTERN.match(value):
            counts["email"] += 1
        if PHONE_PATTERN.match(value):
            counts["phone"] += 1
        if ID_PATTERN.match(value) and len(value) <= 32:
            counts["id"] += 1
        if _is_int(value):
            counts["integer"] += 1
        if _is_float(value):
            counts["float"] += 1
        if _is_date(value):
            counts["date"] += 1

    total = len(sample)
    if counts["email"] / total >= 0.7:
        return "email"
    if counts["phone"] / total >= 0.7:
        return "phone"
    if counts["date"] / total >= 0.7:
        return "date"
    if counts["boolean"] / total >= 0.7:
        return "boolean"
    if counts["integer"] / total >= 0.9 and counts["float"] / total < 0.95:
        return "integer"
    if counts["float"] / total >= 0.9:
        return "float"
    if counts["id"] / total >= 0.85 and len(set(sample)) / total >= 0.4:
        return "id"
    unique_ratio = len(set(sample)) / total
    if unique_ratio <= 0.15 and total > 10:
        return "categorical"
    return "text"


def detect_column_profile(series: pd.Series) -> Dict[str, Any]:
    values = [_normalize_value(value) for value in series.astype(str).tolist()]
    cleaned = [value for value in values if value != ""]
    unique_count = len(set(cleaned))
    total = len(values)
    missing_count = len([value for value in values if value == ""])
    blank_ratio = missing_count / total if total else 0.0
    detected_type = _detect_type(cleaned)
    distinct_ratio = unique_count / len(cleaned) if cleaned else 0.0
    return {
        "column_name": series.name,
        "detected_type": detected_type,
        "total_rows": total,
        "missing_count": missing_count,
        "missing_ratio": round(blank_ratio, 3),
        "unique_count": unique_count,
        "distinct_ratio": round(distinct_ratio, 3),
        "sample_values": cleaned[:5],
        "has_control_chars": bool(any(CONTROL_CHAR_PATTERN.search(value) for value in cleaned)),
        "is_categorical": detected_type == "categorical",
    }


def detect_schema(frame: pd.DataFrame) -> List[Dict[str, Any]]:
    return [detect_column_profile(frame[col]) for col in frame.columns.tolist()]


def detect_schema_summary(frame: pd.DataFrame) -> Dict[str, Any]:
    schema = detect_schema(frame)
    type_counts = Counter(item["detected_type"] for item in schema)
    return {
        "column_count": frame.shape[1],
        "row_count": frame.shape[0],
        "type_distribution": dict(type_counts),
        "columns": schema,
    }
