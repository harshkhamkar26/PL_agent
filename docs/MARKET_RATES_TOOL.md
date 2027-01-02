# Live FX & Crypto Reference Tool (`tools/market_rates.py`)

Adds auditable, zero-dependency FX and spot crypto reference lookups matching `PL_agent`'s evidence-grounded design. Verified via [apipulse-workbench](https://github.com/harshkhamkar26/apipulse-workbench).

## Providers & Resilience
- **Primary FX:** `Frankfurter` (`api.frankfurter.dev`, ECB-backed)
- **Automatic Fallback FX:** `fawazahmed0/currency-api` CDN (150+ currencies, no rate limits)
- **Crypto Spot:** `CoinGecko` simple price API

Every returned payload includes `_meta` provenance (`source`, `fallback_used`, `cached`, `latency_ms`, `fetched_at`).

## Quick Usage

```python
from tools.market_rates import convert_amount, get_crypto_spot_prices, get_fx_rates

fx = get_fx_rates("USD", ("INR", "EUR", "GBP"))
inr = convert_amount(100, "USD", "INR")
btc = get_crypto_spot_prices(("bitcoin", "ethereum"), ("usd", "inr"))
```
