import re
import time
from typing import Any, Dict, List, Optional

import pandas as pd
from dateutil.parser import parse as parse_date

from logger import get_logger
from services.quality import calculate_quality_score
from services.schema_detection import detect_schema, detect_schema_summary
from utils.file_utils import download_csv_from_url, get_source_name, read_uploaded_csv

logger = get_logger(__name__)
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_PATTERN = re.compile(r"^\+?[0-9\s\-\(\)]{6,25}$")
ID_PATTERN = re.compile(r"^[A-Za-z0-9_\-]+$")
CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x08\x0B\x0C\x0E-\x1F]")


def _build_issue(row_number: int, column_name: str, error_type: str, description: str) -> Dict[str, Any]:
    return {
        "row_number": row_number,
        "column_name": column_name,
        "error_type": error_type,
        "description": description,
        "suggested_fix": _suggest_fix(error_type, column_name),
    }


def _suggest_fix(error_type: str, column_name: str = "") -> str:
    fixes = {
        "Missing Value": "Provide the required value.",
        "Whitespace Issue": "Trim leading and trailing spaces.",
        "Control Character": "Remove hidden control characters.",
        "Invalid Email": "Use a valid email like user@example.com.",
        "Invalid Phone": "Use a recognized phone format with country code.",
        "Invalid Date": "Use a standard date format such as YYYY-MM-DD.",
        "Invalid Integer": "Enter a whole number without decimals.",
        "Invalid Number": "Enter a valid numeric value.",
        "Invalid ID": "Use only letters, numbers, underscores, or dashes.",
        "Duplicate Row": "Remove or consolidate duplicate rows.",
        "Outlier": "Verify whether the value is correct or should be corrected.",
        "Corrupted Rows": "Inspect the file for malformed rows and resubmit.",
    }
    return fixes.get(error_type, "Review the value and apply the correct business format.")

def _parse_date(value: str) -> bool:
    try:
        parse_date(value, fuzzy=False)
        return True
    except Exception:
        return False


def _is_numeric(value: str) -> bool:
    try:
        float(value)
        return True
    except Exception:
        return False


def _index_outliers(series: pd.Series) -> List[int]:
    numeric = pd.to_numeric(series.replace("", pd.NA), errors="coerce")
    if numeric.empty or numeric.dropna().empty:
        return []
    q1 = numeric.quantile(0.25)
    q3 = numeric.quantile(0.75)
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    return numeric[(numeric < lower) | (numeric > upper)].index.tolist()


def _find_whitespace_issue(value: str) -> bool:
    return value != value.strip() and value != ""


def _find_control_character(value: str) -> bool:
    return bool(CONTROL_CHAR_PATTERN.search(value))


def _compile_column_issues(df: pd.DataFrame, schema: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []
    invalid_row_indexes = set()

    for profile in schema:
        column = profile["column_name"]
        detected_type = profile["detected_type"]
        series = df[column].astype(str)

        for index, value in series.items():
            raw_value = str(value)
            normalized_value = raw_value.strip()
            row_number = index + 2

            if normalized_value == "":
                issues.append(_build_issue(row_number, column, "Missing Value", "Missing or empty value detected."))
                invalid_row_indexes.add(index)
                continue

            if _find_whitespace_issue(raw_value):
                issues.append(_build_issue(row_number, column, "Whitespace Issue", "Leading or trailing whitespace found."))
                invalid_row_indexes.add(index)

            if _find_control_character(raw_value):
                issues.append(_build_issue(row_number, column, "Control Character", "Hidden control characters detected."))
                invalid_row_indexes.add(index)

            if detected_type == "email" and normalized_value and not EMAIL_PATTERN.match(normalized_value):
                issues.append(_build_issue(row_number, column, "Invalid Email", "Email format does not match expected pattern."))
                invalid_row_indexes.add(index)
            if detected_type == "phone" and normalized_value and not PHONE_PATTERN.match(normalized_value):
                issues.append(_build_issue(row_number, column, "Invalid Phone", "Phone number format does not match expected pattern."))
                invalid_row_indexes.add(index)
            if detected_type == "date" and normalized_value and not _parse_date(normalized_value):
                issues.append(_build_issue(row_number, column, "Invalid Date", "Date value is not in a recognized format."))
                invalid_row_indexes.add(index)
            if detected_type == "integer" and normalized_value and not normalized_value.isdigit():
                issues.append(_build_issue(row_number, column, "Invalid Integer", "Value is not a valid integer."))
                invalid_row_indexes.add(index)
            if detected_type == "float" and normalized_value and not _is_numeric(normalized_value):
                issues.append(_build_issue(row_number, column, "Invalid Number", "Value is not a valid numeric value."))
                invalid_row_indexes.add(index)
            if detected_type == "id" and normalized_value and not ID_PATTERN.match(normalized_value):
                issues.append(_build_issue(row_number, column, "Invalid ID", "Identifier contains unsupported characters."))
                invalid_row_indexes.add(index)

    duplicate_mask = df.duplicated(keep=False)
    for index in duplicate_mask[duplicate_mask].index:
        row_number = index + 2
        issues.append(_build_issue(row_number, "row", "Duplicate Row", "Duplicate row detected in the dataset."))
        invalid_row_indexes.add(index)

    for profile in schema:
        if profile["detected_type"] in {"integer", "float"}:
            outlier_indexes = _index_outliers(df[profile["column_name"]].astype(str))
            for index in outlier_indexes:
                row_number = index + 2
                issues.append(_build_issue(row_number, profile["column_name"], "Outlier", "Value is unusually distant from the expected range."))
                invalid_row_indexes.add(index)

    return issues, invalid_row_indexes


def validate_csv_source(uploaded_file=None, file_name: Optional[str] = None, external_url: Optional[str] = None) -> Dict[str, Any]:
    start_time = time.perf_counter()
    source = get_source_name(file_name, external_url)
    file_size = 0
    corrupted_rows = 0
    frame = pd.DataFrame()

    try:
        if external_url:
            frame, file_size, corrupted_rows = download_csv_from_url(external_url)
        else:
            frame, file_size, corrupted_rows = read_uploaded_csv(uploaded_file)
    except Exception as exc:
        logger.error("Failed to load CSV source: %s", exc)
        return {
            "status": "error",
            "message": str(exc),
            "file_info": {
                "filename": source,
                "source": source,
                "file_size": file_size,
                "corrupted_rows": corrupted_rows,
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
            },
            "schema": {},
            "metrics": {},
            "errors_df": pd.DataFrame(),
            "valid_df": pd.DataFrame(),
            "invalid_df": pd.DataFrame(),
        }

    file_info = {
        "filename": source,
        "source": source,
        "file_size": file_size,
        "corrupted_rows": corrupted_rows,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
    }

    if frame.empty:
        return {
            "status": "invalid",
            "message": "The uploaded CSV contains no data.",
            "file_info": file_info,
            "schema": {},
            "metrics": {
                "row_count": 0,
                "column_count": 0,
                "missing_count": 0,
                "duplicate_count": 0,
                "error_count": 0,
                "quality_score": 0.0,
                "completeness_pct": 0.0,
                "consistency_score": 0.0,
                "processing_seconds": 0.0,
            },
            "errors_df": pd.DataFrame(),
            "valid_df": pd.DataFrame(),
            "invalid_df": pd.DataFrame(),
        }

    frame = frame.rename(columns=lambda c: str(c).strip())
    frame["__original_row__"] = frame.index + 2
    frame = frame.copy()
    row_count, column_count = frame.shape
    duplicate_columns = [name for name in frame.columns if list(frame.columns).count(name) > 1]
    schema = detect_schema(frame)
    schema_summary = detect_schema_summary(frame)

    issues, invalid_row_indexes = _compile_column_issues(frame, schema)

    if corrupted_rows > 0:
        issues.append(_build_issue(0, "file", "Corrupted Rows", f"{corrupted_rows} rows were malformed or inconsistent."))

    invalid_df = frame.loc[sorted(invalid_row_indexes)].reset_index(drop=True) if invalid_row_indexes else pd.DataFrame(columns=frame.columns)
    valid_df = frame.drop(index=sorted(invalid_row_indexes)).reset_index(drop=True) if invalid_row_indexes else frame.reset_index(drop=True)

    missing_count = sum(profile["missing_count"] for profile in schema)
    duplicate_count = int(frame.duplicated(keep=False).sum())
    error_count = len(issues)
    invalid_ratio = len(invalid_row_indexes) / row_count if row_count else 0.0
    missing_ratio = missing_count / (row_count * column_count) if row_count and column_count else 0.0
    consistency_score = max(0.0, 1.0 - (error_count / (row_count * column_count + 1)))

    metrics = {
        "row_count": row_count,
        "column_count": column_count,
        "missing_count": missing_count,
        "duplicate_count": duplicate_count,
        "error_count": error_count,
        "quality_score": calculate_quality_score({
            "missing_ratio": missing_ratio,
            "duplicate_ratio": duplicate_count / row_count if row_count else 0.0,
            "invalid_ratio": invalid_ratio,
            "consistency_score": consistency_score,
        }),
        "completeness_pct": round(100.0 - missing_ratio * 100.0, 2),
        "consistency_score": round(consistency_score, 3),
        "processing_seconds": round(time.perf_counter() - start_time, 3),
    }

    status = "valid" if error_count == 0 else "invalid"
    if row_count == 0:
        status = "invalid"

    errors_df = pd.DataFrame(issues)

    logger.info(
        "Completed validation for %s: rows=%s columns=%s status=%s",
        source,
        row_count,
        column_count,
        status,
    )

    return {
        "status": status,
        "message": "Validation completed.",
        "file_info": file_info,
        "schema": schema_summary,
        "metrics": metrics,
        "errors_df": errors_df,
        "valid_df": valid_df,
        "invalid_df": invalid_df,
    }
