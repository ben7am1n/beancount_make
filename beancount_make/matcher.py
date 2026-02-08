"""Fuzzy matching of transaction descriptions to beancount accounts.

Uses exact match, substring match, and fuzzy match (via rapidfuzz)
to find the best expense account for a given payee/narration.
"""

from typing import Optional

from rapidfuzz import fuzz, process

from .history import TransactionHistory
from .models import ParsedTransaction

# Default account when no match is found
DEFAULT_EXPENSE_ACCOUNT = "Expenses:Unknown"


class AccountMatcher:
    """Matches transaction payees/narrations to expense accounts."""

    def __init__(
        self,
        history: TransactionHistory,
        default_account: str = DEFAULT_EXPENSE_ACCOUNT,
        fuzzy_threshold: int = 65,
    ):
        self.history = history
        self.default_account = default_account
        self.fuzzy_threshold = fuzzy_threshold
        self._payee_list = history.get_all_payees()
        self._narration_list = history.get_all_narrations()

    def match(self, txn: ParsedTransaction) -> str:
        """Find the best expense account for a transaction.

        Matching strategy (in order):
        1. Exact payee match
        2. Substring payee match (payee contains known payee or vice versa)
        3. Exact narration match
        4. Fuzzy payee match
        5. Fuzzy narration match
        6. Default account
        """
        # 1. Exact payee match
        result = self.history.get_account_for_payee(txn.payee)
        if result:
            return result

        # 2. Substring payee match
        result = self._substring_match_payee(txn.payee)
        if result:
            return result

        # 3. Exact narration match
        result = self.history.get_account_for_narration(txn.narration)
        if result:
            return result

        # 4. Fuzzy payee match
        result = self._fuzzy_match(txn.payee, self._payee_list, is_payee=True)
        if result:
            return result

        # 5. Fuzzy narration match
        result = self._fuzzy_match(
            txn.narration, self._narration_list, is_payee=False
        )
        if result:
            return result

        # 6. Default
        return self.default_account

    def _substring_match_payee(self, payee: str) -> Optional[str]:
        """Try substring matching against known payees."""
        if not payee:
            return None

        best_match = None
        best_count = 0

        for known_payee in self._payee_list:
            if known_payee in payee or payee in known_payee:
                accounts = self.history.payee_accounts[known_payee]
                total = sum(accounts.values())
                if total > best_count:
                    best_count = total
                    best_match = max(accounts, key=accounts.get)

        return best_match

    def _fuzzy_match(
        self, text: str, candidates: list, is_payee: bool
    ) -> Optional[str]:
        """Use rapidfuzz to find the best fuzzy match."""
        if not text or not candidates:
            return None

        result = process.extractOne(
            text,
            candidates,
            scorer=fuzz.partial_ratio,
            score_cutoff=self.fuzzy_threshold,
        )

        if result is None:
            return None

        matched_text, score, idx = result
        if is_payee:
            return self.history.get_account_for_payee(matched_text)
        else:
            return self.history.get_account_for_narration(matched_text)
