from collections.abc import Callable

from shared.models.product import Product

# Map store slug -> parse function
# Each parser must implement: parse(html: str, metadata: dict) -> list[Product]
_REGISTRY: dict[str, Callable[[str, dict], list[Product]]] = {}


def register(slug: str):
    def decorator(fn):
        _REGISTRY[slug] = fn
        return fn
    return decorator


def get_parser(slug: str) -> Callable[[str, dict], list[Product]]:
    if slug not in _REGISTRY:
        raise KeyError(f"No parser registered for store: {slug!r}")
    return _REGISTRY[slug]


# Import store modules to trigger registration
def _load_stores() -> None:
    from src.stores import example  # noqa: F401


_load_stores()

# Register built-in stores
from src.stores.example import parse as _example_parse  # noqa: E402
_REGISTRY["example"] = _example_parse
