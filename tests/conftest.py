import pytest


@pytest.fixture(autouse=True)
def _no_daily_bonus(request, monkeypatch):
    """The daily login bonus would add 10 coins to every new test account; tests that check exact
    balances assume it's off. Mark a test with @pytest.mark.daily_bonus to keep it on."""
    if request.node.get_closest_marker("daily_bonus") is None:
        from app import coins
        monkeypatch.setattr(coins, "DAILY_BONUS", 0)


def pytest_configure(config):
    config.addinivalue_line("markers", "daily_bonus: keep the daily login bonus switched on")
