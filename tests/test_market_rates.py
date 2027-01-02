"""Unit tests for tools.market_rates (FX fallback, caching, conversion, crypto)."""

from __future__ import annotations

import pytest

from tools.market_rates import (
    clear_rate_cache,
    convert_amount,
    get_crypto_spot_prices,
    get_fx_rates,
)


def setup_function() -> None:
    clear_rate_cache()


def test_get_fx_rates_primary_and_cache() -> None:
    calls = 0

    def fake_fetch(url: str, timeout: float) -> dict:
        nonlocal calls
        calls += 1
        assert "frankfurter.dev" in url
        return {"base": "USD", "date": "2026-12-31", "rates": {"INR": 93.53, "EUR": 0.94}}

    r1 = get_fx_rates("USD", ("INR", "EUR"), fetcher=fake_fetch)
    r2 = get_fx_rates("USD", ("INR", "EUR"), fetcher=fake_fetch)

    assert calls == 1
    assert r1["_meta"]["source"] == "frankfurter"
    assert r1["_meta"]["cached"] is False
    assert r2["_meta"]["cached"] is True
    assert r1["rates"]["INR"] == pytest.approx(93.53)


def test_get_fx_rates_falls_back_to_cdn_when_primary_fails() -> None:
    def flaky_fetch(url: str, timeout: float) -> dict:
        if "frankfurter.dev" in url:
            raise RuntimeError("Upstream 503")
        return {"date": "2027-01-01", "usd": {"inr": 93.60, "eur": 0.95}}

    res = get_fx_rates("USD", ("INR", "EUR"), fetcher=flaky_fetch)
    assert res["_meta"]["source"] == "fawazahmed0-currency-cdn"
    assert res["_meta"]["fallback_used"] is True
    assert "Upstream 503" in res["_meta"]["primary_error"]
    assert res["rates"]["INR"] == pytest.approx(93.60)


def test_convert_amount_and_identity() -> None:
    ident = convert_amount(100, "INR", "INR")
    assert ident["converted"] == 100.0
    assert ident["_meta"]["source"] == "identity"

    conv = convert_amount(
        10,
        "USD",
        "INR",
        fetcher=lambda url, t: {"base": "USD", "date": "2026-12-31", "rates": {"INR": 93.53}},
    )
    assert conv["converted"] == pytest.approx(935.3)


def test_get_crypto_spot_prices_returns_metadata() -> None:
    res = get_crypto_spot_prices(
        ("bitcoin",),
        ("usd", "inr"),
        fetcher=lambda url, t: {"bitcoin": {"usd": 47350.0, "inr": 4430000.0}},
    )
    assert res["_meta"]["source"] == "coingecko"
    assert res["prices"]["bitcoin"]["usd"] == 47350.0
