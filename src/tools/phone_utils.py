"""
Phone Number Utilities
Helper functions for normalizing and validating phone numbers.
"""

import re


def normalize_phone_number(phone: str) -> str:
    """
    Normalize phone number to standard format: XXX-XXXX

    Handles various input formats:
    - "5550101" -> "555-0101"
    - "555 0101" -> "555-0101"
    - "555.0101" -> "555-0101"
    - "(555) 0101" -> "555-0101"
    - "555-0101" -> "555-0101" (already formatted)

    Args:
        phone: Phone number in any format

    Returns:
        Normalized phone number in XXX-XXXX format
    """
    if not phone:
        return phone

    # Remove all non-digit characters
    digits = re.sub(r'\D', '', phone)

    # Check if we have exactly 7 digits (local format)
    if len(digits) == 7:
        return f"{digits[:3]}-{digits[3:]}"

    # If 10 digits, take last 7 (ignore area code prefix like "1")
    # This handles cases like "15550101" or full format
    if len(digits) >= 7:
        last_seven = digits[-7:]
        return f"{last_seven[:3]}-{last_seven[3:]}"

    # If less than 7 digits, return as-is (invalid, will fail validation)
    return phone


def is_valid_phone_number(phone: str) -> bool:
    """
    Check if phone number is valid (7 digits)

    Args:
        phone: Phone number to validate

    Returns:
        True if valid, False otherwise
    """
    if not phone:
        return False

    digits = re.sub(r'\D', '', phone)
    return len(digits) >= 7
