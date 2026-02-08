"""OCR module for reading Alipay/Huabei bill screenshots.

Supports two OCR backends:
  - PaddleOCR (recommended for Chinese text): pip install paddleocr paddlepaddle
  - Tesseract (lighter alternative): pip install pytesseract + system tesseract-ocr

After OCR, the raw text is parsed to extract transaction records.
"""

import re
from datetime import date, datetime
from pathlib import Path
from typing import List, Optional, Tuple

from .models import ParsedTransaction


# ── OCR engine abstraction ──────────────────────────────────────────────────


def _ocr_with_paddle(image_path: str) -> List[str]:
    """Run PaddleOCR and return list of recognized text lines."""
    try:
        from paddleocr import PaddleOCR
    except ImportError:
        raise ImportError(
            "PaddleOCR is not installed. Install with:\n"
            "  pip install paddleocr paddlepaddle"
        )

    ocr = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)
    result = ocr.ocr(image_path, cls=True)

    lines = []
    if result and result[0]:
        # Sort by vertical position (y coordinate of top-left corner)
        sorted_results = sorted(result[0], key=lambda x: x[0][0][1])
        for item in sorted_results:
            text = item[1][0]
            if text.strip():
                lines.append(text.strip())
    return lines


def _ocr_with_tesseract(image_path: str) -> List[str]:
    """Run Tesseract OCR and return list of recognized text lines."""
    try:
        import pytesseract
        from PIL import Image
    except ImportError:
        raise ImportError(
            "pytesseract is not installed. Install with:\n"
            "  pip install pytesseract Pillow\n"
            "Also install Tesseract system package with Chinese data:\n"
            "  sudo apt install tesseract-ocr tesseract-ocr-chi-sim"
        )

    image = Image.open(image_path)
    # Use Chinese simplified + English
    text = pytesseract.image_to_string(image, lang="chi_sim+eng")
    return [line.strip() for line in text.splitlines() if line.strip()]


def run_ocr(image_path: str, engine: str = "auto") -> List[str]:
    """Run OCR on an image and return recognized text lines.

    Args:
        image_path: Path to the image file.
        engine: OCR engine to use: "paddle", "tesseract", or "auto".
                "auto" tries PaddleOCR first, then Tesseract.

    Returns:
        List of text lines recognized from the image.
    """
    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")

    if engine == "paddle":
        return _ocr_with_paddle(image_path)
    elif engine == "tesseract":
        return _ocr_with_tesseract(image_path)
    elif engine == "auto":
        # Try PaddleOCR first (better quality), fall back to Tesseract
        try:
            return _ocr_with_paddle(image_path)
        except ImportError:
            pass
        try:
            return _ocr_with_tesseract(image_path)
        except ImportError:
            pass
        raise ImportError(
            "No OCR engine available. Install one of:\n"
            "  pip install paddleocr paddlepaddle   (recommended)\n"
            "  pip install pytesseract Pillow        (+ system tesseract-ocr)"
        )
    else:
        raise ValueError(f"Unknown OCR engine: {engine}")


# ── Parse OCR text into transactions ────────────────────────────────────────

# Common date patterns in Alipay bills
_DATE_PATTERNS = [
    # 2024-01-15 or 2024/01/15
    re.compile(r"(\d{4})[/\-.](\d{1,2})[/\-.](\d{1,2})"),
    # 01-15 or 01/15 (month-day only, year inferred)
    re.compile(r"^(\d{1,2})[/\-.](\d{1,2})\b"),
]

# Amount patterns: ¥99.00, ￥99, 99.00元, -25.50
_AMOUNT_WITH_SYMBOL = re.compile(r"[¥￥]\s*(\d+(?:,\d{3})*(?:\.\d{1,2})?)")
_AMOUNT_WITH_YUAN = re.compile(r"(\d+(?:,\d{3})*\.\d{1,2})\s*元")
_AMOUNT_DECIMAL = re.compile(r"(?<![/\-:\d])(\d+(?:,\d{3})*\.\d{1,2})(?![:/\d])")


def _parse_date(text: str, default_year: Optional[int] = None) -> Optional[date]:
    """Try to parse a date from text."""
    if default_year is None:
        default_year = date.today().year

    # Full date: 2024-01-15
    m = _DATE_PATTERNS[0].search(text)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass

    # Month-day only: 01-15
    m = _DATE_PATTERNS[1].match(text)
    if m:
        try:
            return date(default_year, int(m.group(1)), int(m.group(2)))
        except ValueError:
            pass

    return None


def _parse_amount(text: str) -> Optional[float]:
    """Try to extract a monetary amount from text."""
    # Priority 1: currency symbol prefix (¥99.00)
    m = _AMOUNT_WITH_SYMBOL.search(text)
    if m:
        return float(m.group(1).replace(",", ""))
    # Priority 2: number followed by 元 (99.00元)
    m = _AMOUNT_WITH_YUAN.search(text)
    if m:
        return float(m.group(1).replace(",", ""))
    # Priority 3: standalone decimal number not part of date/time (99.00)
    m = _AMOUNT_DECIMAL.search(text)
    if m:
        return float(m.group(1).replace(",", ""))
    return None


def _extract_year_from_lines(lines: List[str]) -> Optional[int]:
    """Try to find a year reference in OCR lines (e.g., '2024年1月' in bill title)."""
    for line in lines[:10]:  # Check first few lines for bill header
        m = re.search(r"(\d{4})\s*年", line)
        if m:
            return int(m.group(1))
    return None


def parse_ocr_transactions(
    lines: List[str],
    default_year: Optional[int] = None,
) -> List[ParsedTransaction]:
    """Parse OCR text lines into transaction records.

    Handles common Alipay Huabei bill layouts:
    - List format: "01/15  淘宝某店铺  ¥99.00"
    - Detail format: multi-line with labeled fields

    Args:
        lines: OCR text lines.
        default_year: Year to use when date has no year. Defaults to current year.

    Returns:
        List of ParsedTransaction objects.
    """
    if not lines:
        return []

    # Try to extract year from bill header
    if default_year is None:
        default_year = _extract_year_from_lines(lines) or date.today().year

    # Detect which format this looks like
    detail_indicators = ["交易对方", "商品说明", "商品名称", "付款方式"]
    has_detail_fields = any(
        any(kw in line for kw in detail_indicators) for line in lines
    )

    if has_detail_fields:
        # Try detail format first (multi-line labeled fields)
        transactions = _parse_detail_format(lines, default_year)
        if transactions:
            return transactions

    # Try list format (one transaction per line)
    transactions = _parse_list_format(lines, default_year)
    if transactions:
        return transactions

    # Fallback: try the other format
    if not has_detail_fields:
        transactions = _parse_detail_format(lines, default_year)

    return transactions


def _parse_list_format(
    lines: List[str], default_year: int
) -> List[ParsedTransaction]:
    """Parse list-style bill: each line is one transaction.

    Expected format variations:
        01/15  淘宝某店铺  ¥99.00
        01-15 美团外卖 -25.50
        2024-01-15 滴滴出行 35.00元
    """
    transactions = []

    for line in lines:
        # Skip header / summary lines
        if any(
            kw in line
            for kw in ["花呗账单", "已还清", "待还", "总计", "合计", "账单", "还款"]
        ):
            continue

        txn_date = _parse_date(line, default_year)
        amount = _parse_amount(line)

        if txn_date is None or amount is None:
            continue

        # Extract payee: text between date and amount
        # Remove date portion and amount portion, the rest is the payee/narration
        cleaned = line
        for pat in _DATE_PATTERNS:
            cleaned = pat.sub("", cleaned, count=1)
        for pat in (_AMOUNT_WITH_SYMBOL, _AMOUNT_WITH_YUAN, _AMOUNT_DECIMAL):
            cleaned = pat.sub("", cleaned)
        payee = cleaned.strip().strip("-–—").strip()

        if not payee:
            payee = "未知商户"

        is_expense = "-" in line.split(payee)[0] if payee in line else True

        transactions.append(
            ParsedTransaction(
                date=txn_date,
                payee=payee,
                narration="",
                amount=amount,
                is_expense=is_expense,
                payment_method="花呗",
            )
        )

    return transactions


def _parse_detail_format(
    lines: List[str], default_year: int
) -> List[ParsedTransaction]:
    """Parse detail-style bill: each transaction spans multiple lines.

    Expected format:
        交易对方：淘宝某店铺
        商品说明：购买商品xxx
        创建时间：2024-01-15 14:30:00
        金额：¥99.00
    """
    transactions = []
    current: dict = {}

    for line in lines:
        if "交易对方" in line and "：" in line:
            # Start of a new transaction block or payee field
            if current.get("payee") and current.get("amount"):
                transactions.append(_build_transaction(current, default_year))
            current = {"payee": line.split("：", 1)[1].strip()}
        elif "商品" in line and "：" in line:
            current["narration"] = line.split("：", 1)[1].strip()
        elif ("时间" in line or "日期" in line) and "：" in line:
            date_part = line.split("：", 1)[1].strip()
            current["date_str"] = date_part
        elif "金额" in line:
            amount = _parse_amount(line)
            if amount is not None:
                current["amount"] = amount
        elif "花呗" in line:
            current["payment_method"] = "花呗"

    # Don't forget the last block
    if current.get("payee") and current.get("amount"):
        transactions.append(_build_transaction(current, default_year))

    return transactions


def _build_transaction(fields: dict, default_year: int) -> ParsedTransaction:
    """Build a ParsedTransaction from extracted fields."""
    txn_date = None
    if "date_str" in fields:
        txn_date = _parse_date(fields["date_str"], default_year)
    if txn_date is None:
        txn_date = date.today()

    return ParsedTransaction(
        date=txn_date,
        payee=fields.get("payee", "未知商户"),
        narration=fields.get("narration", ""),
        amount=fields.get("amount", 0.0),
        is_expense=True,
        payment_method=fields.get("payment_method", "花呗"),
    )
