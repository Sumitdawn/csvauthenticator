import io
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import pandas as pd

from logger import get_logger

logger = get_logger(__name__)

REQUIRED_COLUMNS = [
    "employee_id",
    "employee_name",
    "department",
    "email",
    "phone",
    "joining_date",
]
MAX_FILE_SIZE = 5 * 1024 * 1024
EXPECTED_COLUMNS = set(REQUIRED_COLUMNS)
SPECIAL_CHAR_FIELDS = {"employee_name", "department"}
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_PATTERN = re.compile(r"^\+?[0-9\s\-\(\)]{8,22}$")
NAME_PATTERN = re.compile(r"^[A-Za-z0-9\s\.\-]+$")


def _is_empty_value(value: Optional[str]) -> bool:
    if value is None:
        return True
    return str(value).strip() == ""


def _validate_email(value: str) -> bool:
    return isinstance(value, str) and bool(EMAIL_PATTERN.match(value.strip()))


def _validate_phone(value: str) -> bool:
    if not isinstance(value, str) or _is_empty_value(value):
        return False
    digits = re.sub(r"\D", "", value)
    return 8 <= len(digits) <= 15


def _validate_date(value: str) -> bool:
    if not isinstance(value, str) or _is_empty_value(value):
        return False
    for fmt in ["%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"]:
        try:
            datetime.strptime(value.strip(), fmt)
            return True
        except ValueError:
            continue
    return False


def _validate_integer(value: str) -> bool:
    if _is_empty_value(value):
        return False
    try:
        int(str(value).strip())
        return True
    except (ValueError, TypeError):
        return False


def _validate_text(value: str) -> bool:
    return isinstance(value, str) and bool(NAME_PATTERN.match(value.strip()))


def _normalize_columns(columns: List[str]) -> List[str]:
    return [str(col).strip().lower() for col in columns]


def _read_csv(uploaded_file: io.BytesIO) -> pd.DataFrame:
    uploaded_file.seek(0)
    return pd.read_csv(uploaded_file, dtype=str, keep_default_na=False, na_values=[""])


def _build_error_row(
    row_number: int,
    field_name: str,
    error_type: str,
    error_description: str,
) -> Dict[str, object]:
    return {
        "row_number": row_number,
        "field_name": field_name,
        "error_type": error_type,
        "error_description": error_description,
    }


def validate_csv(uploaded_file: object, filename: str) -> Dict[str, object]:
    file_errors: List[Dict[str, object]] = []
    invalid_row_indexes = set()
    validation_status = "Valid"
    file_size = 0
    missing_columns: List[str] = []
    unexpected_columns: List[str] = []

    try:
        uploaded_file.seek(0)
        raw_data = uploaded_file.read()
        file_size = len(raw_data)
        stream = io.BytesIO(raw_data)
    except Exception as exc:
        logger.error("Failed to read uploaded file: %s", exc)
        return {
            "status": "error",
            "message": "Unable to read the uploaded file.",
            "errors_df": pd.DataFrame(),
            "valid_df": pd.DataFrame(),
            "invalid_df": pd.DataFrame(),
            "metrics": {},
            "file_info": {},
        }

    if not filename.lower().endswith(".csv"):
        file_errors.append(_build_error_row(0, "file_type", "Incorrect File Type", "The uploaded file is not a CSV."))
        validation_status = "Invalid"

    if file_size == 0:
        file_errors.append(_build_error_row(0, "file_size", "Empty File", "The uploaded CSV does not contain any data."))
        validation_status = "Invalid"

    if file_size > MAX_FILE_SIZE:
        file_errors.append(_build_error_row(0, "file_size", "File Size Limit", "The uploaded file exceeds the 5 MB limit."))
        validation_status = "Invalid"

    if validation_status == "Invalid" and file_size == 0:
        metrics = {
            "total_records": 0,
            "valid_records": 0,
            "invalid_records": 0,
            "duplicate_records": 0,
            "missing_values": 0,
        }
        return {
            "status": validation_status,
            "message": "File validation failed.",
            "errors_df": pd.DataFrame(file_errors),
            "valid_df": pd.DataFrame(),
            "invalid_df": pd.DataFrame(),
            "metrics": metrics,
            "file_info": {
                "filename": filename,
                "file_size": file_size,
                "timestamp": datetime.utcnow().isoformat(),
            },
        }

    try:
        df = _read_csv(stream)
    except Exception as exc:
        logger.error("CSV parsing failed: %s", exc)
        file_errors.append(_build_error_row(0, "parse_error", "Parse Error", "Unable to parse the CSV file. Please verify the file structure."))
        validation_status = "Invalid"
        df = pd.DataFrame()

    if df.empty and file_size > 0:
        file_errors.append(_build_error_row(0, "empty_data", "Empty CSV", "The CSV file does not include any records."))
        validation_status = "Invalid"

    if not df.empty:
        original_columns = _normalize_columns(list(df.columns))
        df.columns = original_columns
        missing_columns = [col for col in REQUIRED_COLUMNS if col not in original_columns]
        unexpected_columns = [col for col in original_columns if col not in EXPECTED_COLUMNS]

        if missing_columns:
            validation_status = "Invalid"
            for missing in missing_columns:
                file_errors.append(
                    _build_error_row(0, missing, "Missing Column", f"Required column '{missing}' is not present.")
                )

        if unexpected_columns:
            validation_status = "Invalid"
            for unexpected in unexpected_columns:
                file_errors.append(
                    _build_error_row(0, unexpected, "Unexpected Column", f"Column '{unexpected}' is not expected by the validation rules.")
                )

        if not missing_columns and not df.empty:
            duplicate_mask = df.duplicated(keep=False)
            for index, is_duplicate in duplicate_mask.items():
                if is_duplicate:
                    invalid_row_indexes.add(index)
                    file_errors.append(
                        _build_error_row(
                            index + 2,
                            "row",
                            "Duplicate Row",
                            "The row contains duplicate values compared to another row.",
                        )
                    )

            for index, row in df.iterrows():
                row_number = index + 2
                for column in REQUIRED_COLUMNS:
                    value = row.get(column)

                    if _is_empty_value(value):
                        invalid_row_indexes.add(index)
                        file_errors.append(
                            _build_error_row(
                                row_number,
                                column,
                                "Missing Value",
                                f"Required value is missing for '{column}'.",
                            )
                        )
                        continue

                    if column == "employee_id" and not _validate_integer(value):
                        invalid_row_indexes.add(index)
                        file_errors.append(
                            _build_error_row(
                                row_number,
                                column,
                                "Invalid Type",
                                "Employee ID must be an integer.",
                            )
                        )

                    if column == "email" and not _validate_email(value):
                        invalid_row_indexes.add(index)
                        file_errors.append(
                            _build_error_row(
                                row_number,
                                column,
                                "Invalid Format",
                                "Email address is not valid.",
                            )
                        )

                    if column == "phone" and not _validate_phone(value):
                        invalid_row_indexes.add(index)
                        file_errors.append(
                            _build_error_row(
                                row_number,
                                column,
                                "Invalid Format",
                                "Phone number is not valid.",
                            )
                        )

                    if column == "joining_date" and not _validate_date(value):
                        invalid_row_indexes.add(index)
                        file_errors.append(
                            _build_error_row(
                                row_number,
                                column,
                                "Invalid Format",
                                "Joining date format is invalid. Expected YYYY-MM-DD or similar.",
                            )
                        )

                    if column in SPECIAL_CHAR_FIELDS and not _validate_text(value):
                        invalid_row_indexes.add(index)
                        file_errors.append(
                            _build_error_row(
                                row_number,
                                column,
                                "Restricted Characters",
                                "Value contains restricted characters.",
                            )
                        )

            df = df[REQUIRED_COLUMNS].copy()

    invalid_rows = df.loc[sorted(invalid_row_indexes)] if not df.empty else pd.DataFrame(columns=REQUIRED_COLUMNS)
    valid_rows = df.loc[~df.index.isin(invalid_row_indexes)] if not df.empty else pd.DataFrame(columns=REQUIRED_COLUMNS)

    if missing_columns or unexpected_columns:
        valid_rows = pd.DataFrame(columns=REQUIRED_COLUMNS)
        invalid_rows = df.copy() if not df.empty else invalid_rows

    metrics = {
        "total_records": int(len(df)),
        "valid_records": int(len(valid_rows)),
        "invalid_records": int(len(invalid_rows)),
        "duplicate_records": int(df.duplicated(keep=False).sum()) if not df.empty else 0,
        "missing_values": int(sum(1 for item in file_errors if item["error_type"] == "Missing Value")),
    }

    if file_errors:
        validation_status = "Invalid"

    errors_df = pd.DataFrame(file_errors)
    if errors_df.empty:
        errors_df = pd.DataFrame(columns=["row_number", "field_name", "error_type", "error_description"])

    logger.info(
        "Completed CSV validation for %s: %s records, %s valid, %s invalid.",
        filename,
        metrics["total_records"],
        metrics["valid_records"],
        metrics["invalid_records"],
    )

    return {
        "status": validation_status,
        "message": "Validation complete.",
        "errors_df": errors_df,
        "valid_df": valid_rows.reset_index(drop=True),
        "invalid_df": invalid_rows.reset_index(drop=True),
        "metrics": metrics,
        "file_info": {
            "filename": filename,
            "file_size": file_size,
            "timestamp": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        },
    }
