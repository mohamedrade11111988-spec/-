from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class OrderState:
    status: str  # open | filled | canceled
    filled: Decimal = Decimal(0)
