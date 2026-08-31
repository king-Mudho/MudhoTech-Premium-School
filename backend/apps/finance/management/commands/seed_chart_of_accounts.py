"""
A working chart of accounts for a Zimbabwean school.

Legacy shipped `glaccount_types`, `glledger_account` and `glsub_account` as
empty structures with no classes and no normal balances, linked to each other by
name strings — so no report could tell an asset from an expense without a
hardcoded list of names.

This seeds a real, minimal chart with the control accounts the Billing postings
need. It is idempotent: safe to re-run, and it never overwrites a code a school
has repurposed for something of its own.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.finance.models import Account, AccountClass, AccountType

# (name, class, sequence)
TYPES = [
    ("Current Assets", AccountClass.ASSET, 10),
    ("Non-Current Assets", AccountClass.ASSET, 20),
    ("Current Liabilities", AccountClass.LIABILITY, 30),
    ("Equity", AccountClass.EQUITY, 40),
    ("Fee Income", AccountClass.INCOME, 50),
    ("Other Income", AccountClass.INCOME, 60),
    ("Cost of Sales", AccountClass.EXPENSE, 70),
    ("Operating Expenses", AccountClass.EXPENSE, 80),
]

# (code, name, type, parent code, is_cash, is_bank)
ACCOUNTS = [
    # Assets
    ("1", "ASSETS", "Current Assets", None, False, False),
    ("1000", "Cash on Hand", "Current Assets", "1", True, False),
    ("1100", "Bank — Current Account", "Current Assets", "1", True, True),
    ("1200", "Accounts Receivable — School Fees", "Current Assets", "1", False, False),
    ("1250", "Accounts Receivable — Trade", "Current Assets", "1", False, False),
    ("1300", "Inventory — Uniforms", "Current Assets", "1", False, False),
    ("1500", "Property, Plant and Equipment", "Non-Current Assets", "1", False, False),
    # The contra of PPE. Its movement IS the depreciation charge, so the cash
    # flow must not also count it as a movement in working capital.
    ("1600", "Accumulated Depreciation", "Non-Current Assets", "1", False, False),
    # Liabilities
    ("2", "LIABILITIES", "Current Liabilities", None, False, False),
    ("2000", "Accounts Payable", "Current Liabilities", "2", False, False),
    ("2100", "Fees Received in Advance", "Current Liabilities", "2", False, False),
    ("2200", "Payroll Liabilities", "Current Liabilities", "2", False, False),
    # Equity
    ("3", "EQUITY", "Equity", None, False, False),
    ("3000", "Accumulated Surplus", "Equity", "3", False, False),
    # Income
    ("4", "INCOME", "Fee Income", None, False, False),
    ("4000", "Tuition and Levy Income", "Fee Income", "4", False, False),
    ("4100", "Uniform Sales", "Other Income", "4", False, False),
    ("4200", "Other Income", "Other Income", "4", False, False),
    ("4300", "Trade Sales", "Other Income", "4", False, False),
    ("4400", "Transport Income", "Other Income", "4", False, False),
    # Expenses
    ("5", "EXPENSES", "Operating Expenses", None, False, False),
    ("5000", "Cost of Uniforms Sold", "Cost of Sales", "5", False, False),
    ("5100", "Discounts Allowed", "Operating Expenses", "5", False, False),
    ("5200", "Salaries and Wages", "Operating Expenses", "5", False, False),
    ("5300", "Utilities", "Operating Expenses", "5", False, False),
    ("5400", "Repairs and Maintenance", "Operating Expenses", "5", False, False),
    ("5500", "Bank Charges", "Operating Expenses", "5", False, False),
    ("5600", "Purchases and Supplies", "Operating Expenses", "5", False, False),
    # Non-cash charges. Module 10 posts depreciation here; module 26 adds
    # impairment. Both reduce the surplus without moving cash.
    ("5700", "Depreciation", "Operating Expenses", "5", False, False),
    ("5800", "Impairment Loss", "Operating Expenses", "5", False, False),
]

#: Cash-flow classification, by account code.
#:
#: ★ A property of the account, set once. Legacy answered questions of this
#: shape by matching text at report time — `stripos($description, 'labor')` split
#: cost of sales, and `strtolower(trim($journal['cashbook'])) === 'sales returns
#: journal'` decided whether a credit was a return, so renaming a cashbook
#: silently stopped returns being deducted from revenue.
CASH_FLOW = {
    "1500": "investing",      # buying and selling capital assets
    "1600": "non_cash",       # the contra of the depreciation charge
    "3000": "financing",      # funds put in or taken out
}

#: Expenses that reduce the surplus without moving cash.
NON_CASH_CHARGES = {"5700", "5800"}


class Command(BaseCommand):
    help = "Seed a minimal working chart of accounts. Idempotent."

    @transaction.atomic
    def handle(self, *args, **options):
        types = {}
        for name, account_class, sequence in TYPES:
            obj, _ = AccountType.objects.get_or_create(
                name=name,
                defaults={"account_class": account_class, "sequence": sequence},
            )
            types[name] = obj

        created = 0
        for code, name, type_name, parent_code, is_cash, is_bank in ACCOUNTS:
            parent = Account.objects.filter(code=parent_code).first() if parent_code else None
            _, was_created = Account.objects.get_or_create(
                code=code,
                defaults={
                    "name": name,
                    "type": types[type_name],
                    "parent": parent,
                    "is_cash_account": is_cash,
                    "is_bank_account": is_bank,
                    "cash_flow_section": CASH_FLOW.get(code, ""),
                    "is_non_cash_charge": code in NON_CASH_CHARGES,
                },
            )
            created += int(was_created)

        self.stdout.write(
            self.style.SUCCESS(
                f"Chart of accounts ready: {len(types)} types, "
                f"{Account.objects.count()} accounts ({created} new)."
            )
        )
