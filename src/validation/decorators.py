from functools import wraps
from typing import Callable

from src.validation.validator_chain import ValidatorChain


def validate_input(validator: ValidatorChain) -> Callable:
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            data = None
            if args:
                data = args[0]
            elif "data" in kwargs:
                data = kwargs["data"]
            if data is not None:
                validator.validate_or_raise(data)
            return func(*args, **kwargs)
        return wrapper
    return decorator
