import os
from functools import wraps


def langfuse_enabled() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def observe(name: str = None):
    """Langfuse @observe hook that cleanly no-ops when cloud keys are absent."""
    def decorator(func):
        if langfuse_enabled():
            try:
                from langfuse import observe as lf_obs
                return lf_obs(name=name)(func)
            except Exception:
                pass

        @wraps(func)
        def wrapper(*args, **kwargs):
            return func(*args, **kwargs)

        return wrapper

    return decorator
