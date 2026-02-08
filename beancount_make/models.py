"""Data models for parsed transactions."""

from dataclasses import dataclass, field
from datetime import date
from typing import Optional


@dataclass
class ParsedTransaction:
    """A transaction parsed from Alipay CSV or OCR."""

    date: date
    payee: str
    narration: str
    amount: float
    is_expense: bool  # True = 支出, False = 收入
    status: str = ""
    category: str = ""  # Alipay's own category if available
    payment_method: str = ""  # 花呗 / 余额 / 银行卡 etc.


@dataclass
class AccountRule:
    """A learned rule mapping payee keywords to accounts."""

    keyword: str
    account: str
    count: int = 0  # how many times this pattern appeared in history
