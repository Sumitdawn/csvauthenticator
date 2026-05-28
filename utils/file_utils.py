import csv
import io
from typing import Optional, Tuple

import pandas as pd
import requests
from logger import get_logger

logger = get_logger(__name__)
MAX_FILE_SIZE = 50 * 1024 * 1024


def _validate_download_size(content: bytes) -> None:
    if len(content) > MAX_FILE_SIZE:
        raise ValueError("CSV exceeds the maximum supported size of 50 MB.")


def _detect_corrupted_rows(content: str, expected_columns: int) -> int:
    try:
        lines = content.splitlines()
        sample = "\n".join(lines[:20])
        dialect = csv.Sniffer().sniff(sample)
        reader = csv.reader(lines, dialect)
        corrupted = sum(1 for row in reader if len(row) != expected_columns)
        return corrupted
    except Exception:
        return 0


def read_uploaded_csv(uploaded_file) -> Tuple[pd.DataFrame, int, int]:
    uploaded_file.seek(0)
    raw_data = uploaded_file.read()
    _validate_download_size(raw_data)
    decoded = raw_data.decode("utf-8", errors="replace")
    try:
        buffer = io.StringIO(decoded)
        frame = pd.read_csv(buffer, dtype=str, keep_default_na=False, na_values=[""], low_memory=False)
        frame.columns = [str(col).strip() for col in frame.columns.tolist()]
        corrupted_count = _detect_corrupted_rows(decoded, len(frame.columns))
        return frame, len(raw_data), corrupted_count
    except Exception as exc:
        logger.error("CSV upload parsing failed: %s", exc)
        raise


def download_csv_from_url(url: str) -> Tuple[pd.DataFrame, int, int]:
    response = requests.get(url, timeout=20)
    response.raise_for_status()
    content = response.content
    _validate_download_size(content)
    decoded = content.decode("utf-8", errors="replace")
    try:
        data = io.StringIO(decoded)
        frame = pd.read_csv(data, dtype=str, keep_default_na=False, na_values=[""], low_memory=False)
        frame.columns = [str(col).strip() for col in frame.columns.tolist()]
        corrupted_count = _detect_corrupted_rows(decoded, len(frame.columns))
        return frame, len(content), corrupted_count
    except Exception as exc:
        logger.error("CSV external parsing failed: %s", exc)
        raise


def get_source_name(file_name: Optional[str], url: Optional[str]) -> str:
    if url:
        return f"external_url:{url}"
    return file_name or "uploaded_csv"
