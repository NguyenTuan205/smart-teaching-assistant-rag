"""Shared Excel reading and cell normalization helpers for Bulk Import services."""
import zipfile

import pandas as pd
from openpyxl.utils.exceptions import InvalidFileException


def clean_cell(value) -> str:
    """Return a stripped string for an Excel cell, treating NaN/None as empty."""
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def read_excel_dataframe(file, required_columns: tuple[str, ...], normalize_spaces: bool = False):
    """
    Read an Excel file and normalize column headers.
    Returns (df, None) on success or (None, error_message) on failure.
    """
    try:
        df = pd.read_excel(file, engine="openpyxl")
    except (ValueError, OSError, KeyError, zipfile.BadZipFile, InvalidFileException):
        return None, "Định dạng file Excel không hợp lệ hoặc không thể đọc."

    if normalize_spaces:
        df.columns = [str(col).strip().lower().replace(" ", "_") for col in df.columns]
    else:
        df.columns = [str(col).strip().lower() for col in df.columns]

    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        return None, f"File thiếu các cột bắt buộc: {', '.join(missing)}."

    return df, None


def build_import_result(
    *,
    success: bool,
    message: str,
    created: int = 0,
    updated: int = 0,
    skipped: int = 0,
    errors: list[dict] | None = None,
) -> dict:
    """Build a consistent Bulk Import response payload."""
    payload = {
        "success": success,
        "message": message,
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "errors": errors or [],
    }
    if not success:
        payload["error"] = message
    return payload
