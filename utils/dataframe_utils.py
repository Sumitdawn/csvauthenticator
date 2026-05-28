import math
from typing import List, Tuple

import pandas as pd


def paginate_dataframe(frame: pd.DataFrame, page: int, page_size: int) -> Tuple[pd.DataFrame, int]:
    total_pages = math.ceil(len(frame) / page_size) if len(frame) else 1
    start = (page - 1) * page_size
    end = start + page_size
    return frame.iloc[start:end], total_pages


def highlight_problem_rows(frame: pd.DataFrame, problems: List[int]) -> pd.DataFrame:
    if frame.empty or not problems:
        return frame
    return frame.assign(_problem_row=frame.index.isin(problems).astype(int))


def format_bytes(value: int) -> str:
    if value < 1024:
        return f"{value} B"
    if value < 1024**2:
        return f"{value / 1024:.1f} KB"
    return f"{value / 1024**2:.1f} MB"
