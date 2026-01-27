"""Utility functions and helpers."""

from __future__ import annotations

import re
from typing import Any


def extract_numeric_price(price_str: str | None) -> float | None:
    """Extract numeric value from a price string."""
    if not price_str:
        return None
    
    # Remove currency symbols and normalize
    cleaned = re.sub(r"[^\d.,]", "", price_str)
    
    # Handle different decimal separators
    if "," in cleaned and "." in cleaned:
        # Assume comma is thousands separator
        cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        # Could be decimal separator (European) or thousands
        parts = cleaned.split(",")
        if len(parts[-1]) == 2:
            # Likely decimal separator
            cleaned = cleaned.replace(",", ".")
        else:
            # Thousands separator
            cleaned = cleaned.replace(",", "")
    
    try:
        return float(cleaned)
    except ValueError:
        return None


def truncate_text(text: str, max_length: int = 300, suffix: str = "...") -> str:
    """Truncate text to max length with suffix."""
    if len(text) <= max_length:
        return text
    return text[: max_length - len(suffix)] + suffix


def normalize_stock_status(status: str | None) -> str:
    """Normalize stock status to standard values."""
    if not status:
        return "in_stock"
    
    status_lower = status.lower().strip()
    
    if any(word in status_lower for word in ["out", "unavailable", "sold", "no stock"]):
        return "out_of_stock"
    elif any(word in status_lower for word in ["limited", "low", "few"]):
        return "limited"
    else:
        return "in_stock"


def format_price(
    price: float | None,
    currency: str = "BDT",
    locale: str = "en",
) -> str:
    """Format price for display."""
    if price is None:
        return "Price not available"
    
    # Simple formatting (could be enhanced with locale support)
    if price == int(price):
        formatted = f"{int(price):,}"
    else:
        formatted = f"{price:,.2f}"
    
    currency_symbols = {
        "BDT": "৳",
        "USD": "$",
        "EUR": "€",
        "GBP": "£",
    }
    
    symbol = currency_symbols.get(currency, currency)
    return f"{symbol} {formatted}"


def sanitize_html(text: str) -> str:
    """Remove HTML tags from text."""
    return re.sub(r"<[^>]+>", "", text).strip()


def chunk_list(lst: list[Any], chunk_size: int) -> list[list[Any]]:
    """Split a list into chunks of specified size."""
    return [lst[i : i + chunk_size] for i in range(0, len(lst), chunk_size)]
