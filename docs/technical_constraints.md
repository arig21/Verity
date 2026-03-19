# Verity — Technical Constraints Reference

> **Last updated:** March 18, 2026
> **Purpose:** Hard limits imposed by external APIs that Verity depends on. Use this document when designing polling intervals, alert pipelines, and user-facing feature boundaries.

---

## 1. Etherscan API

**Base URL:** `https://api.etherscan.io/api`
**Auth:** API key required (query param `&apikey=YOUR_KEY`)
**Docs:** https://docs.etherscan.io

### Rate Limits by Plan

| Plan | Calls / Second | Calls / Day | Approx. Monthly Cost | Notes |
|------|---------------|-------------|----------------------|-------|
| **Free** | 5 | 100,000 | $0 | Reduced chain coverage since late 2025 |
| **Lite** | 5 | 100,000 | ~$20 | Full chain coverage restored |
| **Standard** | 10 | 200,000 | ~$49 | API Pro tier entry point |
| **Advanced** | 20 | 500,000 | ~$99 (est.) | Suitable for mid-scale monitoring |
| **Professional** | 30 | 1,000,000 | ~$199 (est.) | High-frequency production use |

> Pricing estimates based on publicly reported figures as of early 2026. Confirm exact costs at [etherscan.io/apis](https://etherscan.io/apis) — Etherscan consolidated API Pro subscriptions into the main account system in January 2025.

### Key Free Tier Restrictions (Changed Late 2025)

Etherscan restricted free API access to **~90% of chains** as of late 2025. Chains **no longer free**:

- **Avalanche** (AVAX)
- **Base**
- **BNB Chain** (BSC)
- **Optimism** (OP)

Chains that **remain free**: Ethereum mainnet, testnets, and most other EVM networks.

> All **verified contract endpoints** (source code, ABI, contract verification) remain free across all chains regardless of plan.

### Etherscan API v2 (Multichain)

Etherscan introduced **API v2** (`https://api.etherscan.io/v2/api?chainid=1`) supporting multi-chain queries under a single API key. Rate limits apply globally across chains (not per-chain), so multi-chain queries consume from the same bucket.

### Verity Implications

```
5 calls/sec (free) → max ~432,000 calls/day theoretical
Safe polling interval: 1 request every 250ms per endpoint (free tier)
Recommended: Standard plan (10 calls/sec) for alert pipeline
At 10 calls/sec: budget ~3 calls/sec for whale tracking, 3 for token prices, 4 for event logs
```

**Watch out for:**
- `{"status":"0","message":"NOTOK","result":"Max rate limit reached"}` → HTTP 200 with error body (not 429)
- Daily limit resets at UTC midnight
- Each chain query counts separately toward daily quota on free/lite plans

---

## 2. CoinGecko API

**Base URL:** `https://api.coingecko.com/api/v3`
**Auth:** Demo plan requires `x-cg-demo-api-key` header; paid plans use `x-cg-pro-api-key`
**Docs:** https://docs.coingecko.com

### Rate Limits by Plan

| Plan | Rate Limit | Monthly Call Quota | Monthly Cost | Overage Fee |
|------|-----------|-------------------|--------------|-------------|
| **Demo (Free)** | ~30 calls/min (dynamic) | No hard cap, throttled | $0 | N/A — throttled |
| **Analyst** | 500 calls/min | 500,000 calls/mo | ~$129 | $250 / 500K calls |
| **Pro** | 500 calls/min | 2,000,000 calls/mo | ~$499 | $250 / 500K calls |
| **Enterprise** | Custom | Custom | ~$999+/mo | Custom |

### Free (Demo) Plan — Important Caveats

The Demo plan rate limit is **not a fixed number**. It is **dynamic** — advertised as "~30 calls/min" but actual throughput varies from 5–15 calls/min to 30 calls/min depending on global platform load at the moment of request.

- **All requests count** toward the rate limit regardless of HTTP status code (even 429s consume a token)
- No hard monthly call cap, but sustained high usage will result in throttling or temporary blocks
- Rate limit header: `x-ratelimit-remaining` and `x-ratelimit-reset` are returned on paid plans; not guaranteed on Demo

### Error Codes

| Code | Meaning | Action |
|------|---------|--------|
| `429 Too Many Requests` | Rate limit exceeded | Back off exponentially; check `Retry-After` header |
| `403 Forbidden` | Invalid or missing API key | Verify key; Demo key required even on free tier |
| `10002` | API key missing | Add `x-cg-demo-api-key` header |
| `10004` | API key invalid | Regenerate key in CoinGecko dashboard |

### GeckoTerminal (DeFi DEX Data)

For DEX / on-chain price data, CoinGecko's **GeckoTerminal API** (`https://api.geckoterminal.com/api/v2`) is a separate endpoint:
- **Free**: 30 calls/min, public access, no key required
- Covers Uniswap V3, Curve, Balancer, and 1000+ DEX pools
- Pool OHLCV data, liquidity depth, and real-time trade streaming

### Verity Implications

```
Demo plan: assume worst-case 5 calls/min for safety; build adaptive throttling
Analyst plan (recommended): 500 calls/min = ~8.3 calls/sec
Design polling loops with jitter (±10–15% random delay) to avoid burst clustering
Cache price responses aggressively: ETH price TTL = 30s minimum, token prices = 60s
GeckoTerminal free tier adequate for DEX pool monitoring at current Verity scale
```

**Watch out for:**
- Demo plan has no SLA — downtime or latency spikes are not compensated
- `x-cg-demo-api-key` must be renewed if unused for 30+ days
- Overage on paid plans: $250 per additional 500K calls — budget carefully at Pro tier

---

## 3. Telegram Bot API

**Base URL:** `https://api.telegram.org/bot{TOKEN}/`
**Auth:** Bot token from [@BotFather](https://t.me/botfather)
**Docs:** https://core.telegram.org/bots/api

### Rate Limits — Messaging

> **Important:** Telegram does **not officially publish exact rate limit numbers**. Values below are community-validated safe limits. Actual limits are dynamic and depend on bot age, history, and request type. Exceeding limits returns HTTP 429 with `retry_after` field.

| Scope | Safe Limit | Hard Limit (est.) |
|-------|-----------|-------------------|
| **Global (all chats combined)** | 25 msg/sec | 30 msg/sec |
| **Single chat** | 1 msg/sec | ~1 msg/sec |
| **Same group (messages)** | 15 msg/min | 20 msg/min |
| **Same group (edits)** | 15 edits/min | 20 edits/min |
| **Bulk broadcast (free)** | 25 msg/sec | 30 msg/sec |
| **Bulk broadcast (Stars/paid)** | Up to 1,000 msg/sec | 1,000 msg/sec |

### Paid Broadcasts (Telegram Stars)

Telegram introduced **Paid Broadcasts** via [@BotFather](https://t.me/botfather), enabling higher throughput at cost:

- **Activation requirement:** Bot must hold ≥ 10,000 Telegram Stars AND have ≥ 100,000 monthly active users
- **Cost:** 0.1 Stars per message beyond the free 30 msg/sec threshold
- **Max throughput:** 1,000 msg/sec with Stars enabled
- **Use case:** Mass alert distribution to large subscriber bases (relevant if Verity scales to 100K+ users)

### Other API Method Limits

| Method | Limit |
|--------|-------|
| `sendMessage` / `sendPhoto` / media | Subject to global + per-chat limits above |
| `editMessageText` | 20 edits/min per group |
| `getChatMember` | ~30 calls/sec (shared pool) |
| `getUpdates` (polling) | 1 request at a time; max timeout 50s |
| `setWebhook` | 40 calls/sec |
| Webhook payload size | 50 MB max |
| Message text length | 4,096 characters (UTF-16 code units) |
| Caption length | 1,024 characters |
| Inline keyboard buttons per row | 8 max |

### Error Handling

| Error | Code | Action |
|-------|------|--------|
| `Too Many Requests` | 429 | Read `retry_after` (seconds) from response; sleep and retry |
| `Bad Request: message is too long` | 400 | Truncate to 4,096 chars or split into multiple messages |
| `Forbidden: bot was blocked by the user` | 403 | Remove user from active subscriber list |
| `Bad Gateway` | 502 | Transient Telegram infra issue; retry with exponential backoff |

### Verity Implications

```
Alert pipeline design:
  - Max safe sustained throughput: 20 msg/sec (leaves buffer below 30/sec global limit)
  - Per-user alert: 1 msg/sec per chat — enforce debounce on whale event triggers
  - Group alerts: max 1 per 4 seconds per group to stay well within 20/min limit
  - Implement queue with priority lanes: CRITICAL alerts first, INFO alerts batched
  - Retry logic: exponential backoff starting at retry_after + 500ms jitter

For Verity's current scale (pre-100K users):
  - Free tier is adequate — no Stars requirement
  - Design for 30 msg/sec ceiling from day 1 to avoid re-architecting at scale
  - Use sendMessage with parse_mode=HTML for alert formatting (avoids MarkdownV2 escaping pitfalls)
```

---

## 4. Summary — Verity Operating Envelope

| Constraint | Free Tier | Recommended Paid |
|-----------|-----------|-----------------|
| **Etherscan calls/sec** | 5 | 10 (Standard, ~$49/mo) |
| **Etherscan calls/day** | 100,000 | 200,000 |
| **Etherscan chains** | ETH + most EVM (no Base/BNB/AVAX/OP) | All chains (Lite+) |
| **CoinGecko calls/min** | ~5–30 (dynamic) | 500 (Analyst, $129/mo) |
| **CoinGecko calls/month** | Throttled | 500,000 |
| **Telegram msg/sec (global)** | 30 | 30 (free); 1,000 (Stars) |
| **Telegram msg/min (per group)** | 20 | 20 |
| **Telegram single chat** | 1/sec | 1/sec |

### Minimum viable paid stack (recommended for production)

```
Etherscan Standard:  ~$49/mo   →  10 calls/sec, 200K/day, full chain coverage
CoinGecko Analyst:   $129/mo   →  500 calls/min, 500K/mo quota
Telegram:            $0/mo     →  free tier sufficient until 100K MAU
─────────────────────────────────────────────────────────────────
Total:               ~$178/mo  →  solid production floor for Verity v1
```

---

## 5. Additional APIs to Document (Future)

- **Alchemy / Infura** — ETH node RPC limits (free: 300M compute units/mo on Alchemy)
- **Dune Analytics** — Query API rate limits (free: 10 queries/day; Plus: unlimited)
- **Whale Alert** — REST API limits (free: 10 calls/min, 1000/day)
- **OpenAI / Anthropic** — LLM API rate limits if used for on-chain text summarisation
- **Moralis** — Web3 data API (free: 40K requests/day; Pro: 300K/day)

---

*Sources: Etherscan documentation (docs.etherscan.io), CoinGecko support (support.coingecko.com), Telegram Bot FAQ (core.telegram.org/bots/faq), community rate-limit documentation (grammy.dev, python-telegram-bot wiki), and third-party analysis (CCN, TheBulldog.law, Gramio.dev). Verify all limits directly with provider docs before making architectural decisions — limits are subject to change without notice.*
