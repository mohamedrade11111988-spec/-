from decimal import Decimal as D

import pytest
from cryptography.fernet import Fernet

from app.core.crypto import decrypt, encrypt, mask
from app.strategy.grid import Market, plan_grid

M = Market(D("0.01"), D("0.000001"), D("1"), D("0.001"))


def test_encryption_roundtrip():
    key = Fernet.generate_key().decode()
    token = encrypt("secret-value-1234", key)
    assert "secret" not in token and decrypt(token, key) == "secret-value-1234"
    assert mask("secret-value-1234") == "****1234"


def test_grid_is_profitable_and_within_capital():
    plan = plan_grid(D(370), D(80000), D(100000), 10, M)
    assert len(plan) == 10
    assert all(c.net_profit > 0 for c in plan)
    assert sum(c.buy_qty * c.buy_price for c in plan) <= D(370) * D("0.9")


@pytest.mark.parametrize("capital,cells", [(370, 200), (5, 10)])
def test_unsafe_grids_rejected(capital, cells):
    with pytest.raises(ValueError):
        plan_grid(D(capital), D(80000), D(100000), cells, M)
