"""Zero-dependency live FX and crypto reference rates tool for PL_agent.

Designed to match PL_agent's evidence-grounded design: every returned rate
envelope carries explicit provenance metadata (source, fallback_used, cached,
fetched_at) so portfolio analytics remain auditable.

Verified no-auth providers (via ApiPulse Workbench):
- Primary FX: Frankfurter (https://api.frankfurter.dev/v1/latest)
- Fallback FX: fawazahmed0/currency-api CDN (150+ currencies, no rate limits)
- Crypto spot: CoinGecko simple/price
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Callable

USER_AGENT = "pl-agent-market-rates/1.0"
JsonFetcher = Callable[[str, float], Any]


def default_json_fetcher(url: str, timeout: float = 10.0) -> Any:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


_RATE_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}


def clear_rate_cache() -> None:
    """Clear the in-memory FX and crypto cache."""
    _RATE_CACHE.clear()


def _cache_get(key: str) -> dict[str, Any] | None:
    entry = _RATE_CACHE.get(key)
    if entry is None:
        return None
    expires_at, payload = entry
    if time.monotonic() > expires_at:
        _RATE_CACHE.pop(key, None)
        return None
    return {**payload, "_meta": {**payload["_meta"], "cached": True}}


def get_fx_rates(
    base: str = "USD",
    symbols: tuple[str, ...] = ("INR", "EUR", "GBP", "JPY"),
    *,
    timeout: float = 10.0,
    ttl_seconds: float = 1800.0,
    fetcher: JsonFetcher = default_json_fetcher,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Fetch auditable FX rates with automatic Frankfurter -> CDN fallback."""
    norm_base = base.strip().upper()
    norm_symbols = tuple(s.strip().upper() for s in symbols if s.strip())
    if len(norm_base) != 3 or not norm_base.isalpha():
        raise ValueError(f"Expected 3-letter ISO currency code, got: {base!r}")

    cache_key = f"fx:{norm_base}:{','.join(norm_symbols)}"
    if use_cache:
        hit = _cache_get(cache_key)
        if hit is not None:
            return hit

    started = time.perf_counter()
    try:
        sym_param = urllib.parse.quote(",".join(norm_symbols))
        raw = fetcher(f"https://api.frankfurter.dev/v1/latest?base={norm_base}&symbols={sym_param}", timeout)
        payload = {
            "base": str(raw.get("base", norm_base)),
            "date": str(raw.get("date", "")),
            "rates": {str(k).upper(): float(v) for k, v in (raw.get("rates") or {}).items()},
            "_meta": {
                "source": "frankfurter",
                "fallback_used": False,
                "cached": False,
                "latency_ms": round((time.perf_counter() - started) * 1000),
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            },
        }
    except Exception as primary_err:
        lower = norm_base.lower()
        cdn = fetcher(
            f"https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/{lower}.json",
            timeout,
        )
        table = cdn.get(lower) or {}
        rates = {
            sym: float(table[sym.lower()])
            for sym in norm_symbols
            if sym.lower() in table
        }
        payload = {
            "base": norm_base,
            "date": str(cdn.get("date", "")),
            "rates": rates,
            "_meta": {
                "source": "fawazahmed0-currency-cdn",
                "fallback_used": True,
                "primary_error": str(primary_err),
                "cached": False,
                "latency_ms": round((time.perf_counter() - started) * 1000),
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            },
        }

    if use_cache:
        _RATE_CACHE[cache_key] = (time.monotonic() + ttl_seconds, payload)
    return payload


def convert_amount(
    amount: float,
    from_currency: str,
    to_currency: str,
    **kwargs: Any,
) -> dict[str, Any]:
    """Convert ``amount`` using live auditable FX rates."""
    src = from_currency.strip().upper()
    dst = to_currency.strip().upper()
    if src == dst:
        return {
            "amount": float(amount),
            "from": src,
            "to": dst,
            "rate": 1.0,
            "converted": float(amount),
            "_meta": {"source": "identity", "fallback_used": False, "cached": False},
        }
    fx = get_fx_rates(base=src, symbols=(dst,), **kwargs)
    if dst not in fx["rates"]:
        raise KeyError(f"FX rate not available for {src}->{dst} from {fx['_meta']['source']}")
    rate = fx["rates"][dst]
    return {
        "amount": float(amount),
        "from": src,
        "to": dst,
        "rate": rate,
        "converted": round(float(amount) * rate, 4),
        "as_of": fx["date"],
        "_meta": fx["_meta"],
    }


def get_crypto_spot_prices(
    ids: tuple[str, ...] = ("bitcoin", "ethereum", "solana"),
    vs_currencies: tuple[str, ...] = ("usd", "inr"),
    *,
    timeout: float = 10.0,
    ttl_seconds: float = 120.0,
    fetcher: JsonFetcher = default_json_fetcher,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Fetch live CoinGecko spot prices with provenance metadata."""
    id_param = urllib.parse.quote(",".join(ids))
    vs_param = urllib.parse.quote(",".join(vs_currencies))
    cache_key = f"crypto:{id_param}:{vs_param}"
    if use_cache:
        hit = _cache_get(cache_key)
        if hit is not None:
            return hit

    started = time.perf_counter()
    raw = fetcher(
        f"https://api.coingecko.com/api/v3/simple/price?ids={id_param}&vs_currencies={vs_param}&include_24hr_change=true",
        timeout,
    )
    payload = {
        "prices": raw,
        "_meta": {
            "source": "coingecko",
            "fallback_used": False,
            "cached": False,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        },
    }
    if use_cache:
        _RATE_CACHE[cache_key] = (time.monotonic() + ttl_seconds, payload)
    return payload
