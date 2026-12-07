from .base import AddressNeeded, CartNotEmpty, CommerceError, NotAuthenticated, cart_signature
from .mock import MockCommerce
from .swiggy import SwiggyCommerce

mock_commerce = MockCommerce()
swiggy_commerce = SwiggyCommerce()


def get_commerce(mode: str):
    return swiggy_commerce if mode == "live" else mock_commerce


__all__ = [
    "AddressNeeded", "CartNotEmpty", "CommerceError", "NotAuthenticated", "cart_signature",
    "get_commerce", "mock_commerce", "swiggy_commerce",
]
