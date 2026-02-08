"""CLI entry point for beancount-make.

Usage:
    beancount-make alipay-csv INPUT_CSV [options]
    beancount-make alipay-ocr IMAGE [options]
    beancount-make learn BEANCOUNT_FILE [options]
"""

import sys
from pathlib import Path

import click

from . import __version__
from .alipay import parse_alipay_csv
from .generator import (
    DEFAULT_ALIPAY_ACCOUNT,
    DEFAULT_HUABEI_ACCOUNT,
    generate_all,
)
from .history import TransactionHistory
from .matcher import AccountMatcher
from .ocr import parse_ocr_transactions, run_ocr


def _load_history(history_paths: tuple) -> TransactionHistory:
    """Load transaction history from beancount files/directories."""
    hist = TransactionHistory()
    for path in history_paths:
        p = Path(path)
        if p.is_dir():
            count = hist.load_directory(str(p))
            click.echo(f"  Loaded {count} transactions from directory: {p}")
        elif p.is_file():
            count = hist.load_file(str(p))
            click.echo(f"  Loaded {count} transactions from: {p}")
        else:
            click.echo(f"  Warning: {p} not found, skipping", err=True)
    return hist


def _process_and_output(transactions, history_paths, source_account, output, default_account):
    """Shared logic: match transactions to accounts and output beancount text."""
    if not transactions:
        click.echo("No transactions found.")
        return

    click.echo(f"Parsed {len(transactions)} transactions.")

    # Load history for pattern matching
    hist = TransactionHistory()
    if history_paths:
        click.echo("Loading history for auto-categorization...")
        hist = _load_history(history_paths)

    matcher = AccountMatcher(hist, default_account=default_account)

    # Match each transaction to an account
    account_map = {}
    matched_count = 0
    for i, txn in enumerate(transactions):
        account = matcher.match(txn)
        account_map[i] = account
        if account != default_account:
            matched_count += 1

    click.echo(
        f"Auto-categorized {matched_count}/{len(transactions)} transactions."
    )

    # Generate beancount output
    header = f"Auto-generated from Alipay bill ({len(transactions)} transactions)"
    text = generate_all(
        transactions,
        account_map,
        source_account=source_account,
        header_comment=header,
    )

    if output:
        Path(output).write_text(text, encoding="utf-8")
        click.echo(f"Output written to: {output}")
    else:
        click.echo("\n" + "=" * 60)
        click.echo(text)


@click.group()
@click.version_option(version=__version__)
def main():
    """beancount-make: 从支付宝/花呗账单自动生成 beancount 记账记录."""


@main.command("alipay-csv")
@click.argument("input_file", type=click.Path(exists=True))
@click.option(
    "--history",
    "-H",
    multiple=True,
    help="Beancount file or directory to learn patterns from (can be repeated).",
)
@click.option(
    "--output",
    "-o",
    default=None,
    help="Output file path. If not set, prints to stdout.",
)
@click.option(
    "--source-account",
    "-s",
    default=None,
    help=f"Source account (default: auto-detect, Huabei={DEFAULT_HUABEI_ACCOUNT}).",
)
@click.option(
    "--huabei-only",
    is_flag=True,
    default=False,
    help="Only include transactions paid via Huabei (花呗).",
)
@click.option(
    "--default-account",
    "-d",
    default="Expenses:Unknown",
    help="Default expense account when no match is found.",
)
def cmd_alipay_csv(input_file, history, output, source_account, huabei_only, default_account):
    """Import transactions from Alipay CSV export.

    Parse a CSV file exported from Alipay (支付宝) transaction records
    and generate beancount entries. Use --history to point to existing
    beancount files for automatic expense categorization.

    Example:

        beancount-make alipay-csv alipay_record.csv -H main.beancount -o output.bean
    """
    click.echo(f"Parsing Alipay CSV: {input_file}")

    try:
        transactions = parse_alipay_csv(
            input_file,
            skip_closed=True,
            huabei_only=huabei_only,
        )
    except ValueError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)

    _process_and_output(transactions, history, source_account, output, default_account)


@main.command("alipay-ocr")
@click.argument("image_file", type=click.Path(exists=True))
@click.option(
    "--history",
    "-H",
    multiple=True,
    help="Beancount file or directory to learn patterns from (can be repeated).",
)
@click.option(
    "--output",
    "-o",
    default=None,
    help="Output file path. If not set, prints to stdout.",
)
@click.option(
    "--source-account",
    "-s",
    default=DEFAULT_HUABEI_ACCOUNT,
    help=f"Source account (default: {DEFAULT_HUABEI_ACCOUNT}).",
)
@click.option(
    "--engine",
    "-e",
    type=click.Choice(["auto", "paddle", "tesseract"]),
    default="auto",
    help="OCR engine to use.",
)
@click.option(
    "--year",
    "-y",
    default=None,
    type=int,
    help="Year for dates without year (e.g., bill shows 01/15 without 2024).",
)
@click.option(
    "--default-account",
    "-d",
    default="Expenses:Unknown",
    help="Default expense account when no match is found.",
)
def cmd_alipay_ocr(image_file, history, output, source_account, engine, year, default_account):
    """Import transactions from Alipay bill screenshot via OCR.

    Use OCR to read a screenshot of an Alipay/Huabei (花呗) bill
    and generate beancount entries.

    Requires an OCR engine (install one):

        pip install paddleocr paddlepaddle   # recommended

        pip install pytesseract              # lighter alternative

    Example:

        beancount-make alipay-ocr bill.png -H main.beancount -o output.bean
    """
    click.echo(f"Running OCR on: {image_file} (engine={engine})")

    try:
        lines = run_ocr(image_file, engine=engine)
    except ImportError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"OCR failed: {e}", err=True)
        sys.exit(1)

    click.echo(f"OCR recognized {len(lines)} text lines.")

    if not lines:
        click.echo("No text recognized from image.")
        sys.exit(1)

    # Show raw OCR text for debugging
    click.echo("--- OCR text ---")
    for line in lines:
        click.echo(f"  {line}")
    click.echo("--- end ---")

    transactions = parse_ocr_transactions(lines, default_year=year)
    _process_and_output(transactions, history, source_account, output, default_account)


@main.command("learn")
@click.argument("beancount_path", type=click.Path(exists=True))
def cmd_learn(beancount_path):
    """Show learned patterns from existing beancount files.

    Reads a beancount file (or directory of files) and displays
    the payee -> account mappings it learned. Useful for debugging
    auto-categorization.

    Example:

        beancount-make learn ~/accounting/main.beancount
    """
    click.echo(f"Learning from: {beancount_path}")
    hist = _load_history((beancount_path,))
    click.echo()
    click.echo(hist.summary())


if __name__ == "__main__":
    main()
