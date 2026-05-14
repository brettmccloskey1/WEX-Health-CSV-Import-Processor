import pandas as pd
import logging
from typing import List, Any, Set
from datetime import datetime

# Setup independent logging for this module
logger = logging.getLogger(__name__)


def validate_required_columns(df: pd.DataFrame, required_cols: List[str]) -> List[str]:
    """
    Checks if the DataFrame contains all required columns defined in the config.
    Returns a list of any missing columns.
    """
    if not required_cols:
        return []

    actual_cols = set(df.columns)
    # Find items in required_cols that are NOT in actual_cols
    missing = set(required_cols) - actual_cols

    if missing:
        logger.warning(f"Validation failed: Missing columns {missing}")

    return list(missing)


def validate_field_values(value: Any, valid_values: List[str]) -> bool:
    """
    Validates that a field value is in the allowed list (case-insensitive).
    Returns True if valid (or if value is blank/optional), False otherwise.
    """
    if pd.isna(value):
        # Blank is okay here (Required field checks happen elsewhere)
        return True

    # Normalize inputs to upper case strings for comparison
    # We strip whitespace to be safe
    str_value = str(value).upper().strip()
    valid_set = {str(v).upper().strip() for v in valid_values}

    if str_value not in valid_set:
        return False

    return True


def is_valid_age(dob: Any, min_age: int = 0, max_age: int = 120) -> bool:
    """
    Calculates age from DOB and checks if it falls within a reasonable range.
    Returns False if the age is impossible or the date is invalid.
    """
    if pd.isna(dob):
        # Skip validation if empty (handle missing required fields elsewhere)
        return True

    try:
        # Attempt parsing (assuming standardization happened first or handling it here)
        dt_dob = pd.to_datetime(dob, errors='coerce')
        if pd.isna(dt_dob):
            return False  # Invalid date format

        age = (datetime.now() - dt_dob).days / 365.25
        return min_age <= age <= max_age
    except Exception:
        return False


def is_future_date(date_val: Any) -> bool:
    """
    Checks if a date is in the future.
    Returns True if the date is in the future, False otherwise.
    """
    if pd.isna(date_val):
        return False

    try:
        dt_val = pd.to_datetime(date_val, errors='coerce')
        if pd.isna(dt_val):
            return False

        return dt_val > datetime.now()
    except Exception:
        return False


def has_special_characters(text: Any) -> bool:
    """
    Checks if text contains non-ASCII characters (encoding issues).
    Returns True if weird characters are found.
    """
    if pd.isna(text):
        return False

    s = str(text)
    try:
        s.encode('ascii')
        return False
    except UnicodeEncodeError:
        return True
