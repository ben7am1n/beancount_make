"""Generate beancount transaction entries from parsed transactions."""

from datetime import date
from typing import List, Optional

from .models import ParsedTransaction

# Default account names (can be overridden via CLI options)
DEFAULT_HUABEI_ACCOUNT = "Liabilities:Alipay:Huabei"
DEFAULT_ALIPAY_ACCOUNT = "Assets:Alipay:Balance"
DEFAULT_INCOME_ACCOUNT = "Income:Other"


def generate_transaction(
    txn: ParsedTransaction,
    expense_account: str,
    source_account: Optional[str] = None,
) -> str:
    """Generate a single beancount transaction entry.

    Args:
        txn: The parsed transaction.
        expense_account: The expense account to debit.
        source_account: The liability/asset account (e.g., Huabei).
                        If None, inferred from payment_method.

    Returns:
        A formatted beancount transaction string.
    """
    if source_account is None:
        if "花呗" in txn.payment_method:
            source_account = DEFAULT_HUABEI_ACCOUNT
        else:
            source_account = DEFAULT_ALIPAY_ACCOUNT

    flag = "*"
    payee_part = f'"{txn.payee}"' if txn.payee else '""'
    narration_part = f'"{txn.narration}"' if txn.narration else '""'

    lines = [f'{txn.date} {flag} {payee_part} {narration_part}']

    if txn.is_expense:
        lines.append(f"  {expense_account}  {txn.amount:.2f} CNY")
        lines.append(f"  {source_account}")
    else:
        lines.append(f"  {source_account}  {txn.amount:.2f} CNY")
        lines.append(f"  {DEFAULT_INCOME_ACCOUNT}")

    return "\n".join(lines)


def generate_all(
    transactions: List[ParsedTransaction],
    account_map: dict,
    source_account: Optional[str] = None,
    header_comment: Optional[str] = None,
) -> str:
    """Generate beancount entries for a list of transactions.

    Args:
        transactions: List of parsed transactions.
        account_map: Dict mapping index -> expense account name.
        source_account: Override source account for all transactions.
        header_comment: Optional comment to add at the top.

    Returns:
        Complete beancount text with all transactions.
    """
    parts = []

    if header_comment:
        for line in header_comment.splitlines():
            parts.append(f"; {line}")
        parts.append("")

    for i, txn in enumerate(transactions):
        expense_account = account_map.get(i, "Expenses:Unknown")
        entry = generate_transaction(txn, expense_account, source_account)
        parts.append(entry)
        parts.append("")  # blank line between transactions

    return "\n".join(parts)
