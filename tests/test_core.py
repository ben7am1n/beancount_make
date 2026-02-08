"""Basic tests for beancount-make core functionality."""

import os
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).parent
SAMPLE_BEANCOUNT = str(TESTS_DIR / "sample.beancount")
SAMPLE_CSV = str(TESTS_DIR / "sample_alipay.csv")


class TestHistory:
    def test_load_sample(self):
        from beancount_make.history import TransactionHistory

        hist = TransactionHistory()
        count = hist.load_file(SAMPLE_BEANCOUNT)
        assert count == 8

    def test_payee_accounts(self):
        from beancount_make.history import TransactionHistory

        hist = TransactionHistory()
        hist.load_file(SAMPLE_BEANCOUNT)

        # 美团外卖 should map to Food:Delivery (appeared 3 times)
        account = hist.get_account_for_payee("美团外卖")
        assert account == "Expenses:Food:Delivery"

        # 淘宝 -> Shopping:Online
        account = hist.get_account_for_payee("淘宝")
        assert account == "Expenses:Shopping:Online"

        # 滴滴出行 -> Transport:Taxi
        account = hist.get_account_for_payee("滴滴出行")
        assert account == "Expenses:Transport:Taxi"

    def test_unknown_payee(self):
        from beancount_make.history import TransactionHistory

        hist = TransactionHistory()
        hist.load_file(SAMPLE_BEANCOUNT)
        assert hist.get_account_for_payee("不存在的商户") is None

    def test_summary(self):
        from beancount_make.history import TransactionHistory

        hist = TransactionHistory()
        hist.load_file(SAMPLE_BEANCOUNT)
        summary = hist.summary()
        assert "8 transactions" in summary
        assert "美团外卖" in summary


class TestAlipayCSV:
    def test_parse_csv(self):
        from beancount_make.alipay import parse_alipay_csv

        txns = parse_alipay_csv(SAMPLE_CSV)
        # Should skip the closed transaction (交易关闭), keep 5
        assert len(txns) == 5

    def test_csv_fields(self):
        from beancount_make.alipay import parse_alipay_csv

        txns = parse_alipay_csv(SAMPLE_CSV)
        first = txns[0]
        assert first.payee == "美团外卖"
        assert first.narration == "午餐外卖"
        assert first.amount == 28.50
        assert first.is_expense is True

    def test_huabei_filter(self):
        from beancount_make.alipay import parse_alipay_csv

        txns = parse_alipay_csv(SAMPLE_CSV, huabei_only=True)
        # 星巴克 paid via 余额 should be excluded
        payees = [t.payee for t in txns]
        assert "星巴克" not in payees


class TestMatcher:
    def test_exact_match(self):
        from beancount_make.history import TransactionHistory
        from beancount_make.matcher import AccountMatcher
        from beancount_make.models import ParsedTransaction
        from datetime import date

        hist = TransactionHistory()
        hist.load_file(SAMPLE_BEANCOUNT)
        matcher = AccountMatcher(hist)

        txn = ParsedTransaction(
            date=date(2024, 2, 1),
            payee="美团外卖",
            narration="午餐",
            amount=25.0,
            is_expense=True,
        )
        assert matcher.match(txn) == "Expenses:Food:Delivery"

    def test_substring_match(self):
        from beancount_make.history import TransactionHistory
        from beancount_make.matcher import AccountMatcher
        from beancount_make.models import ParsedTransaction
        from datetime import date

        hist = TransactionHistory()
        hist.load_file(SAMPLE_BEANCOUNT)
        matcher = AccountMatcher(hist)

        # "淘宝某店铺" contains "淘宝"
        txn = ParsedTransaction(
            date=date(2024, 2, 1),
            payee="淘宝某店铺",
            narration="",
            amount=50.0,
            is_expense=True,
        )
        assert matcher.match(txn) == "Expenses:Shopping:Online"

    def test_default_account(self):
        from beancount_make.history import TransactionHistory
        from beancount_make.matcher import AccountMatcher
        from beancount_make.models import ParsedTransaction
        from datetime import date

        hist = TransactionHistory()
        hist.load_file(SAMPLE_BEANCOUNT)
        matcher = AccountMatcher(hist)

        txn = ParsedTransaction(
            date=date(2024, 2, 1),
            payee="完全未知商户",
            narration="没见过",
            amount=10.0,
            is_expense=True,
        )
        assert matcher.match(txn) == "Expenses:Unknown"


class TestGenerator:
    def test_generate_expense(self):
        from beancount_make.generator import generate_transaction
        from beancount_make.models import ParsedTransaction
        from datetime import date

        txn = ParsedTransaction(
            date=date(2024, 2, 1),
            payee="美团外卖",
            narration="午餐",
            amount=25.50,
            is_expense=True,
            payment_method="花呗",
        )
        text = generate_transaction(txn, "Expenses:Food:Delivery")
        assert '2024-02-01 * "美团外卖" "午餐"' in text
        assert "Expenses:Food:Delivery  25.50 CNY" in text
        assert "Liabilities:Alipay:Huabei" in text

    def test_generate_income(self):
        from beancount_make.generator import generate_transaction
        from beancount_make.models import ParsedTransaction
        from datetime import date

        txn = ParsedTransaction(
            date=date(2024, 2, 1),
            payee="退款",
            narration="商品退款",
            amount=50.0,
            is_expense=False,
            payment_method="花呗",
        )
        text = generate_transaction(txn, "Expenses:Unknown")
        assert "Income:Other" in text


class TestOCRParser:
    def test_parse_list_format(self):
        from beancount_make.ocr import parse_ocr_transactions

        lines = [
            "花呗账单",
            "2024年1月",
            "01/05 美团外卖 ¥25.50",
            "01/07 淘宝 ¥99.00",
            "01/08 滴滴出行 ¥45.00",
        ]
        txns = parse_ocr_transactions(lines, default_year=2024)
        assert len(txns) == 3
        assert txns[0].payee == "美团外卖"
        assert txns[0].amount == 25.50
        assert txns[1].payee == "淘宝"
        assert txns[2].amount == 45.00

    def test_parse_detail_format(self):
        from beancount_make.ocr import parse_ocr_transactions

        lines = [
            "交易详情",
            "交易对方：淘宝某店铺",
            "商品说明：购买商品xxx",
            "创建时间：2024-01-15 14:30:00",
            "付款方式：花呗",
            "金额：¥99.00",
        ]
        txns = parse_ocr_transactions(lines, default_year=2024)
        assert len(txns) == 1
        assert txns[0].payee == "淘宝某店铺"
        assert txns[0].amount == 99.00

    def test_year_extraction(self):
        from beancount_make.ocr import _extract_year_from_lines

        lines = ["花呗账单", "2023年12月"]
        assert _extract_year_from_lines(lines) == 2023


class TestCLI:
    def test_help(self):
        from click.testing import CliRunner
        from beancount_make.cli import main

        runner = CliRunner()
        result = runner.invoke(main, ["--help"])
        assert result.exit_code == 0
        assert "beancount-make" in result.output

    def test_alipay_csv_command(self):
        from click.testing import CliRunner
        from beancount_make.cli import main

        runner = CliRunner()
        result = runner.invoke(
            main,
            ["alipay-csv", SAMPLE_CSV, "--history", SAMPLE_BEANCOUNT],
        )
        assert result.exit_code == 0
        assert "美团外卖" in result.output
        assert "Expenses:Food:Delivery" in result.output

    def test_learn_command(self):
        from click.testing import CliRunner
        from beancount_make.cli import main

        runner = CliRunner()
        result = runner.invoke(main, ["learn", SAMPLE_BEANCOUNT])
        assert result.exit_code == 0
        assert "美团外卖" in result.output
