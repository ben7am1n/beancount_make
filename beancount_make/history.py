"""Parse beancount history files and learn transaction patterns.

Reads existing .beancount files to build a mapping of
payee/narration keywords to expense accounts, so new transactions
can be automatically categorized.
"""

from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional

from beancount import loader
from beancount.core import data


class TransactionHistory:
    """Learns payee -> expense account patterns from beancount files."""

    def __init__(self):
        # payee -> {account: count}
        self.payee_accounts: Dict[str, Dict[str, int]] = defaultdict(
            lambda: defaultdict(int)
        )
        # narration keywords -> {account: count}
        self.narration_accounts: Dict[str, Dict[str, int]] = defaultdict(
            lambda: defaultdict(int)
        )
        self.total_transactions = 0

    def load_file(self, filepath: str) -> int:
        """Load a beancount file and learn patterns. Returns number of transactions processed."""
        path = Path(filepath)
        if not path.exists():
            raise FileNotFoundError(f"Beancount file not found: {filepath}")

        entries, errors, options = loader.load_file(str(path))
        count = 0
        for entry in entries:
            if isinstance(entry, data.Transaction):
                self._process_transaction(entry)
                count += 1

        self.total_transactions += count
        return count

    def load_directory(self, dirpath: str, pattern: str = "*.beancount") -> int:
        """Load all beancount files from a directory."""
        path = Path(dirpath)
        total = 0
        for f in sorted(path.glob(pattern)):
            total += self.load_file(str(f))
        # Also try .bean extension
        if pattern == "*.beancount":
            for f in sorted(path.glob("*.bean")):
                total += self.load_file(str(f))
        return total

    def _process_transaction(self, txn: data.Transaction):
        """Extract payee -> account mappings from a transaction."""
        payee = (txn.payee or "").strip()
        narration = (txn.narration or "").strip()

        # Find expense accounts in this transaction
        expense_accounts = []
        for posting in txn.postings:
            if posting.account.startswith("Expenses:"):
                expense_accounts.append(posting.account)

        if not expense_accounts:
            return

        for account in expense_accounts:
            if payee:
                self.payee_accounts[payee][account] += 1
            if narration:
                self.narration_accounts[narration][account] += 1
                # Also index individual words from narration (for partial matching)
                for word in narration.split():
                    if len(word) >= 2:
                        self.narration_accounts[word][account] += 1

    def get_account_for_payee(self, payee: str) -> Optional[str]:
        """Get the most frequently used expense account for a payee (exact match)."""
        if payee in self.payee_accounts:
            accounts = self.payee_accounts[payee]
            return max(accounts, key=accounts.get)
        return None

    def get_account_for_narration(self, narration: str) -> Optional[str]:
        """Get the most frequently used expense account for a narration (exact match)."""
        if narration in self.narration_accounts:
            accounts = self.narration_accounts[narration]
            return max(accounts, key=accounts.get)
        return None

    def get_all_payees(self) -> List[str]:
        """Get all known payees."""
        return list(self.payee_accounts.keys())

    def get_all_narrations(self) -> List[str]:
        """Get all known narration keywords."""
        return list(self.narration_accounts.keys())

    def summary(self) -> str:
        """Return a summary of learned patterns."""
        lines = [
            f"Loaded {self.total_transactions} transactions",
            f"Known payees: {len(self.payee_accounts)}",
            f"Known narration keywords: {len(self.narration_accounts)}",
        ]
        if self.payee_accounts:
            lines.append("\nTop payee -> account mappings:")
            # Sort by total count
            sorted_payees = sorted(
                self.payee_accounts.items(),
                key=lambda x: sum(x[1].values()),
                reverse=True,
            )
            for payee, accounts in sorted_payees[:20]:
                best_account = max(accounts, key=accounts.get)
                count = accounts[best_account]
                lines.append(f"  {payee} -> {best_account} ({count}x)")
        return "\n".join(lines)
