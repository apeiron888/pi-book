import re


ACCOUNT_CODE_PATTERN = re.compile(r"^\d{1,3}-\d{1,5}$")
IBAN_PATTERN = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{1,30}$")
SWIFT_PATTERN = re.compile(r"^[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?$")


def validate_account_code(code: str, issues_list: list) -> list:
    if code and not ACCOUNT_CODE_PATTERN.match(code):
        issues_list.append({
            "field": "code",
            "code": "INVALID_ACCOUNT_CODE",
            "message": "Account code must be in format XXX-XXXXX",
        })
    return issues_list


def validate_iban(iban: str, issues_list: list) -> list:
    if iban and not IBAN_PATTERN.match(iban):
        issues_list.append({
            "field": "iban",
            "code": "INVALID_IBAN",
            "message": "Invalid IBAN format",
        })
    return issues_list


def validate_swift(swift: str, issues_list: list) -> list:
    if swift and not SWIFT_PATTERN.match(swift):
        issues_list.append({
            "field": "swift",
            "code": "INVALID_SWIFT",
            "message": "Invalid SWIFT/BIC format",
        })
    return issues_list


VALID_CURRENCIES = {"USD", "EUR", "GBP", "JPY", "CHF", "CAD", "AUD", "CNY", "INR", "BRL", "MXN", "SGD", "HKD", "NOK", "SEK", "NZD", "KRW", "TRY", "ZAR", "PLN"}


def validate_currency_code(currency: str, issues_list: list) -> list:
    if currency and currency.upper() not in VALID_CURRENCIES:
        issues_list.append({
            "field": "currency",
            "code": "INVALID_CURRENCY",
            "message": f"Unsupported currency: {currency}",
        })
    return issues_list


VALID_ACCOUNT_TYPES = {"asset", "liability", "equity", "income", "expense", "contra_asset", "contra_liability"}


def validate_account_type(account_type: str, issues_list: list) -> list:
    if account_type and account_type.lower() not in VALID_ACCOUNT_TYPES:
        issues_list.append({
            "field": "account_type",
            "code": "INVALID_ACCOUNT_TYPE",
            "message": f"Invalid account type: {account_type}",
        })
    return issues_list
