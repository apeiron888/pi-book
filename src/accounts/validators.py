VALID_ACCOUNT_TYPES = {"asset", "liability", "equity", "income", "expense"}
VALID_CURRENCIES = {"USD", "EUR", "GBP", "JPY", "CAD", "AUD", "CHF"}


def validate_account_type(account_type: str) -> None:
    if account_type not in VALID_ACCOUNT_TYPES:
        raise ValueError(f"Invalid account type: {account_type}. Must be one of {VALID_ACCOUNT_TYPES}")


def validate_currency(currency: str) -> None:
    if currency not in VALID_CURRENCIES:
        raise ValueError(f"Invalid currency code: {currency}")
