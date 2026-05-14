import pandas as pd
import re
import logging
from typing import Any, Optional

# Setup independent logging for this module
logger = logging.getLogger(__name__)


def standardize_dates(date_value: Any, format_hint: str = "M/D/Y") -> str:
    """
    A utility to clean up messy date data.
    Takes almost any date format (string, excel serial, etc.) 
    and converts it to MM/DD/YYYY.
    """
    if pd.isna(date_value) or date_value == "":
        return ""

    # --- Handle numeric/serial dates (like from Excel) ---
    if isinstance(date_value, (int, float)):
        try:
            # Assuming standard Excel origin (1899-12-30)
            dt_object = pd.to_datetime(
                date_value, unit='D', origin='1899-12-30')
            return dt_object.strftime('%m/%d/%Y')
        except Exception as e:
            logger.warning(
                f"Could not parse numeric date '{date_value}': {e}")
            return f"INVALID_DATE: {date_value}"

    # --- Handle string dates ---
    try:
        # Try to convert string. This is good at guessing M/D/Y, Y-M-D, etc.
        dt_object = pd.to_datetime(str(date_value))
        return dt_object.strftime('%m/%d/%Y')
    except Exception as e:
        # --- Fallback: Try to parse as serial *string* ---
        try:
            numeric_val = float(str(date_value))
            dt_object = pd.to_datetime(
                numeric_val, unit='D', origin='1899-12-30')
            return dt_object.strftime('%m/%d/%Y')
        except (ValueError, TypeError, OverflowError) as e2:
            logger.warning(
                f"Could not parse date string '{date_value}': {e} / {e2}")
            return f"INVALID_DATE: {date_value}"


def format_ssn(ssn_value: Any) -> str:
    """
    Cleans and validates an SSN.
    Returns a 9-digit string formatted with dashes, 
    or returns a string starting with 'INVALID_SSN' if validation fails.
    """
    if pd.isna(ssn_value):
        return ""    # Return empty for empty input

    # 1. Convert to string and clean (remove dashes, spaces)
    cleaned_ssn = re.sub(r'\D', '', str(ssn_value))

    # 2. Validate 9 digits
    if len(cleaned_ssn) != 9:
        logger.warning(f"Invalid SSN format: {ssn_value}")
        return f"INVALID_SSN: {ssn_value}"

    # 3. Apply formatting
    # Note: If you need specific logic for leading zeros, it happens here
    if cleaned_ssn.startswith('0'):
        return f"{cleaned_ssn[:3]}-{cleaned_ssn[3:5]}-{cleaned_ssn[5:]}"
    else:
        return cleaned_ssn


def get_first_character(value: Any) -> str:
    """Returns the first character of a value (like Middle Initial)"""
    if pd.isna(value):
        return ""

    # Convert to string, strip whitespace, and check if it's empty
    s = str(value).strip()
    if not s:
        return ""

    return s[0]


def capitalize_properly(text: Any, field_type: str = "name") -> str:
    """Intelligently capitalizes text based on its type."""
    if pd.isna(text):
        return ""

    s = str(text).strip()

    if field_type == "state":
        return s.upper()    # oh -> OH

    if field_type == "name":
        # .title is a smart capitalization tool
        return s.title()

    return s    # Default: return the stripped string
