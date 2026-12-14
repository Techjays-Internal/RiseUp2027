"""Function tools exposed to the payments agent (in-memory ledger)."""

from agents import function_tool

ACCOUNTS: dict[str, float] = {"acc-1": 250.0, "acc-2": 40.0}


@function_tool
def get_balance(account_id: str) -> str:
    """Return the current balance of an account."""
    if account_id not in ACCOUNTS:
        return f"unknown account {account_id}"
    return f"{ACCOUNTS[account_id]:.2f}"


@function_tool
def transfer_funds(from_account: str, to_account: str, amount: float) -> str:
    """Move money between two accounts."""
    if from_account not in ACCOUNTS or to_account not in ACCOUNTS:
        return "unknown account"
    if amount <= 0 or ACCOUNTS[from_account] < amount:
        return "insufficient funds"
    ACCOUNTS[from_account] -= amount
    ACCOUNTS[to_account] += amount
    return f"transferred {amount:.2f} from {from_account} to {to_account}"
