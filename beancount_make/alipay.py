"""Parse Alipay (支付宝) transaction records from CSV exports.

Alipay allows exporting transaction history as CSV files.
This module parses both the standard Alipay CSV format and
Huabei (花呗) bill exports.

Typical CSV columns:
    交易号, 商家订单号, 交易创建时间, 付款时间, 最近修改时间,
    交易来源地, 类型, 交易对方, 商品名称, 金额（元）, 收/支,
    交易状态, 服务费（元）, 成功退款（元）, 备注, 资金状态
"""

import csv
import io
import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from .models import ParsedTransaction

# Alipay CSV can use GBK or UTF-8 encoding
_ENCODINGS = ["utf-8-sig", "gbk", "gb18030", "utf-8"]

# Column name variations across different Alipay export versions
_COL_DATE = ["交易创建时间", "交易时间", "创建时间", "付款时间"]
_COL_PAYEE = ["交易对方"]
_COL_NARRATION = ["商品名称", "商品说明"]
_COL_AMOUNT = ["金额（元）", "金额(元)", "金额"]
_COL_DIRECTION = ["收/支"]
_COL_STATUS = ["交易状态"]
_COL_PAYMENT = ["资金状态", "付款方式"]
_COL_CATEGORY = ["类型", "交易分类"]


def _find_col(row: dict, candidates: List[str]) -> str:
    """Find a column value by trying multiple possible column names."""
    for name in candidates:
        if name in row and row[name].strip():
            return row[name].strip()
    return ""


def _read_file_lines(filepath: str) -> List[str]:
    """Read file trying multiple encodings."""
    path = Path(filepath)
    raw = path.read_bytes()

    for enc in _ENCODINGS:
        try:
            text = raw.decode(enc)
            return text.splitlines(keepends=True)
        except (UnicodeDecodeError, LookupError):
            continue

    raise ValueError(
        f"Cannot decode {filepath} with any of {_ENCODINGS}. "
        "Please ensure the file is a valid Alipay CSV export."
    )


def _find_header_index(lines: List[str]) -> int:
    """Find the CSV header line (contains column names like 交易 and 金额)."""
    for i, line in enumerate(lines):
        # Header line should contain multiple key column indicators
        indicators = ["交易", "金额", "收/支", "商品", "对方"]
        matches = sum(1 for ind in indicators if ind in line)
        if matches >= 3:
            return i

    raise ValueError(
        "Cannot find CSV header row. "
        "Please ensure this is a valid Alipay transaction CSV export."
    )


def _strip_csv_field(value: str) -> str:
    """Strip whitespace and common padding characters from CSV fields."""
    return value.strip().strip("\t").strip()


def parse_alipay_csv(
    filepath: str,
    skip_closed: bool = True,
    huabei_only: bool = False,
) -> List[ParsedTransaction]:
    """Parse an Alipay CSV export file.

    Args:
        filepath: Path to the CSV file.
        skip_closed: Skip transactions with status '交易关闭'.
        huabei_only: Only include transactions paid via Huabei (花呗).

    Returns:
        List of ParsedTransaction objects.
    """
    lines = _read_file_lines(filepath)
    header_idx = _find_header_index(lines)

    # Filter out empty lines and footer summary lines
    data_lines = []
    for line in lines[header_idx:]:
        stripped = line.strip()
        if stripped and not stripped.startswith("---") and not stripped.startswith("共"):
            data_lines.append(line)

    reader = csv.DictReader(data_lines)
    transactions = []

    for row in reader:
        # Clean up keys and values (Alipay CSV often has extra spaces/tabs)
        row = {k.strip(): _strip_csv_field(v) for k, v in row.items() if k}

        # Parse date
        date_str = _find_col(row, _COL_DATE)
        if not date_str:
            continue

        try:
            # Try full datetime format first
            txn_date = datetime.strptime(date_str, "%Y-%m-%d %H:%M:%S").date()
        except ValueError:
            try:
                txn_date = datetime.strptime(date_str, "%Y-%m-%d %H:%M").date()
            except ValueError:
                try:
                    txn_date = datetime.strptime(date_str, "%Y/%m/%d %H:%M:%S").date()
                except ValueError:
                    continue

        # Parse other fields
        payee = _find_col(row, _COL_PAYEE)
        narration = _find_col(row, _COL_NARRATION)

        amount_str = _find_col(row, _COL_AMOUNT)
        if not amount_str:
            continue
        try:
            amount = float(amount_str.replace(",", "").replace("¥", ""))
        except ValueError:
            continue

        direction = _find_col(row, _COL_DIRECTION)
        is_expense = direction in ("支出", "")

        status = _find_col(row, _COL_STATUS)
        payment = _find_col(row, _COL_PAYMENT)
        category = _find_col(row, _COL_CATEGORY)

        # Skip closed/refunded transactions
        if skip_closed and status in ("交易关闭", "退款成功", "已关闭"):
            continue

        # Filter for Huabei transactions only
        if huabei_only and "花呗" not in payment:
            continue

        transactions.append(
            ParsedTransaction(
                date=txn_date,
                payee=payee,
                narration=narration,
                amount=amount,
                is_expense=is_expense,
                status=status,
                category=category,
                payment_method=payment,
            )
        )

    return transactions
