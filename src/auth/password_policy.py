import re
from dataclasses import dataclass, field


@dataclass
class PasswordValidationResult:
    is_valid: bool = True
    errors: list[str] = field(default_factory=list)

    def add_error(self, error: str) -> None:
        self.errors.append(error)
        self.is_valid = False


MIN_LENGTH = 8
MAX_LENGTH = 128
REQUIRE_UPPERCASE = True
REQUIRE_LOWERCASE = True
REQUIRE_DIGIT = True
REQUIRE_SPECIAL = True
SPECIAL_CHARS = r"[!@#$%^&*(),.?\":{}|<>_\-]"
PASSWORD_HISTORY_SIZE = 5


def validate_password_strength(password: str) -> PasswordValidationResult:
    result = PasswordValidationResult()

    if len(password) < MIN_LENGTH:
        result.add_error(f"Password must be at least {MIN_LENGTH} characters long")
    if len(password) > MAX_LENGTH:
        result.add_error(f"Password must be at most {MAX_LENGTH} characters long")

    if REQUIRE_UPPERCASE and not re.search(r"[A-Z]", password):
        result.add_error("Password must contain at least one uppercase letter")
    if REQUIRE_LOWERCASE and not re.search(r"[a-z]", password):
        result.add_error("Password must contain at least one lowercase letter")
    if REQUIRE_DIGIT and not re.search(r"\d", password):
        result.add_error("Password must contain at least one digit")
    if REQUIRE_SPECIAL and not re.search(SPECIAL_CHARS, password):
        result.add_error("Password must contain at least one special character")

    return result


def check_password_history(new_password: str, previous_hashes: list[str], verify_func: callable) -> bool:
    for old_hash in previous_hashes[:PASSWORD_HISTORY_SIZE]:
        if verify_func(new_password, old_hash):
            return False
    return True


PASSWORD_COMPLEXITY_SCORE = {
    "very_weak": 0,
    "weak": 1,
    "medium": 2,
    "strong": 3,
    "very_strong": 4,
}


def score_password(password: str) -> int:
    score = 0
    if len(password) >= 8:
        score += 1
    if len(password) >= 12:
        score += 1
    if re.search(r"[A-Z]", password) and re.search(r"[a-z]", password):
        score += 1
    if re.search(r"\d", password):
        score += 1
    if re.search(SPECIAL_CHARS, password):
        score += 1
    return score
