# Verity Dashboard — Inspiration & UI/UX Improvement Plan

> **Purpose:** After the first version of `dashboard/app.py` is built and working,
> use this document to prioritise the specific UI/UX upgrades that will make Verity
> feel like a professional tool rather than a Streamlit prototype.
>
> **Last updated:** March 18, 2026

---

## Reference Projects Studied

These open-source Streamlit crypto and fintech dashboards were analysed for patterns,
strengths, and anti-patterns:

| Project | What it does well | Source |
|---------|------------------|--------|
| `streamlit/example-app-crypto-dashboard` | Clean metric cards, Binance API integration, minimal layout | [GitHub](https://github.com/streamlit/example-app-crypto-dashboard) |
| `Jeanfabra/cryptodashboard-streamlit` | Real-time updates via API polling loop inside Streamlit, good use of columns | [GitHub](https://github.com/Jeanfabra/cryptodashboard-streamlit) |
| `poltys/Streamlit-Cryptocurrencies-Dashboard` | Technical indicators sidebar, CSV/XLSX upload for custom data, return/loss visualisation | [GitHub](https://github.com/poltys/Streamlit-Cryptocurrencies-Dashboard) |
| `nickgiegerich/streamlit-crypto-dashboard` | Simple, fast-loading; clear time-range selector pattern | [GitHub](https://github.com/nickgiegerich/streamlit-crypto-dashboard) |
| Real-Time Kafka + Streamlit pipeline (Moritz, Medium) | Kafka → OHLC candlestick streaming; shows how to push latency down to near real-time | [Medium](https://medium.com/@mlvoss0202/real-time-crypto-dashboard-feature-engineering-pipeline-using-python-uv-ruff-streamlit-201b19c1351a) |

---

## 5 Specific UI/UX Improvements to Make After V1

---

### Improvement 1 — Live Alert Feed Sidebar (Priority: High)

**The problem with V1:** Streamlit dashboards typically render a static snapshot and require a full page refresh to show new data. Most crypto dashboard examples studied just show historical charts — there is no "live" feel, which is a mismatch for a whale *alert* product.

**The improvement:** Add a persistent, auto-refreshing alert feed in the right sidebar column (not the Streamlit sidebar — use a right-side `st.column`). Each new whale transaction that crosses the threshold gets an entry like:

```
🐋  14:23:01
Cumberland DRW  ·  IN
14,800 ETH  ·  $30.8M
──────────────────────
🔴  14:19:44
jaredfromsubway.eth  ·  OUT
3,200 ETH  ·  $6.6M
```

Use `st.empty()` with a `time.sleep(30)` loop inside `st.fragment` (Streamlit ≥1.37 fragments allow partial re-renders without re-running the whole page) so only the feed panel refreshes, not the entire dashboard.

**Reference pattern:** The Kafka/Streamlit real-time pipeline by Moritz demonstrates how to isolate the "live" section from the "static" section using Streamlit's fragment API — apply the same idea to the alert feed.

**Implementation note:** `st.fragment(run_every=30)` is available in Streamlit ≥1.37. Add to `requirements.txt` minimum: `streamlit>=1.37`.

---

### Improvement 2 — Dark Theme + Verity Brand Colour Palette (Priority: High)

**The problem with V1:** Default Streamlit uses a white background with blue accents. Every crypto dashboard studied that looks professional has a dark theme — it's the industry standard for trading and analytics tools (TradingView, Nansen, Arkham, Dune all use dark mode). A light-background Verity will feel amateurish compared to competitors.

**The improvement:** Add a `.streamlit/config.toml` file to the project root with a custom dark theme:

```toml
[theme]
base              = "dark"
primaryColor      = "#218EFE"      # Verity electric blue (matches competitor_analysis.docx)
backgroundColor   = "#0D1B2A"      # Near-black navy
secondaryBackgroundColor = "#1B2D3E"  # Slightly lighter navy for cards/sidebars
textColor         = "#E8EDF2"      # Soft white
font              = "sans serif"
```

Apply consistent metric card styling with `st.markdown` and custom CSS injected via `st.markdown("""<style>...</style>""", unsafe_allow_html=True)` for:
- Rounded card borders (`border-radius: 8px`)
- Subtle box shadows (`box-shadow: 0 2px 8px rgba(33,142,254,0.15)`)
- Monospace font for wallet addresses (`font-family: 'JetBrains Mono', monospace`)

**Reference pattern:** The InsightBig "Crypto Dashboard with Custom CSS in Streamlit" article demonstrates the exact `st.markdown` CSS injection technique used across all the professional examples studied.

---

### Improvement 3 — Whale Volume Heatmap by Hour-of-Day × Day-of-Week (Priority: Medium)

**The problem with V1:** Line charts of transaction volume over time are the default in every crypto dashboard and tell you *when* volume happened, but not *when it tends to happen*. For a whale intelligence tool, knowing that 70% of your tracked wallets move large amounts between 14:00–18:00 UTC on weekdays is genuinely actionable.

**The improvement:** Add a heatmap chart showing average whale transaction volume bucketed by hour-of-day (y-axis, 0–23 UTC) against day-of-week (x-axis, Mon–Sun). Build from the `verity.db` SQLite data — query all stored transactions, group by `strftime('%H', timestamp)` and `strftime('%w', timestamp)`, and render with Plotly's `px.imshow()`:

```python
import plotly.express as px

# heatmap_data: 7×24 DataFrame of avg USD volume per cell
fig = px.imshow(
    heatmap_data,
    labels=dict(x="Day of Week", y="Hour (UTC)", color="Avg Volume $"),
    color_continuous_scale="Blues",
    aspect="auto",
)
st.plotly_chart(fig, use_container_width=True)
```

Show this below the main time-series chart with a heading: **"When Do Whales Move? (Historical Pattern)"**

**Reference pattern:** No studied project had this. It is a genuine gap across all five reference dashboards — a direct feature differentiator for Verity.

---

### Improvement 4 — Per-Wallet Profile Drill-Down Page (Priority: Medium)

**The problem with V1:** Streamlit crypto dashboards universally show aggregate charts. None of the five studied projects let you click on a specific wallet and see its full history. For a whale *intelligence* tool this is the most obvious missing piece — the console monitor already shows per-wallet data, but the dashboard should make it interactive.

**The improvement:** Use Streamlit's `st.selectbox` (or `st.dataframe` with `on_select` callback, available ≥1.35) to let users drill into any tracked wallet:

```
┌─────────────────────────────────────────────────────┐
│  🔍  Wallet Profile: Cumberland DRW                 │
│  0xCFFa...0703  ·  Category: Institutional OTC      │
│                                                      │
│  All-time tracked volume:  $2.4B                    │
│  Transactions this week:   14                        │
│  Avg transaction size:     $31.2M                   │
│                                                      │
│  [Volume over time chart — Plotly line]             │
│  [IN vs OUT breakdown — Plotly bar]                 │
│  [Full transaction table — st.dataframe]            │
└─────────────────────────────────────────────────────┘
```

Implement as a Streamlit multi-page app (`pages/wallet_profile.py`) — Streamlit's native multi-page routing handles this with zero extra config as of v1.28+.

**Reference pattern:** The `poltys` dashboard's sidebar filter pattern (select a coin → all charts update) is the closest analogue. Extend the same idea: select a wallet → all charts and stats update to show that wallet's history.

---

### Improvement 5 — KPI Summary Row with Delta Indicators (Priority: High)

**The problem with V1:** Without summary numbers at the top of the page, the dashboard requires users to interpret charts to understand what's happening. Professional fintech dashboards (Bloomberg, Nansen, Arkham) always lead with a row of headline KPIs.

**The improvement:** Add a row of five `st.metric()` cards as the very first element on the page:

```python
col1, col2, col3, col4, col5 = st.columns(5)

col1.metric("Transactions (24h)",  "47",    delta="+12 vs yesterday")
col2.metric("Volume (24h)",        "$284M", delta="+$61M vs yesterday")
col3.metric("Wallets Active",      "14/20", delta="4 new")
col4.metric("Largest Single Tx",   "$44M",  delta="Cumberland DRW")
col5.metric("Top Token",           "ETH",   delta="38 of 47 txns")
```

The `delta` parameter on `st.metric()` automatically renders green/red arrows — no custom CSS needed. Pull all five numbers directly from `src/database.py`'s existing `get_stats()` function (or extend it) to keep the dashboard layer thin.

**Reference pattern:** The `streamlit/example-app-crypto-dashboard` official example uses a similar metric row at the top but only shows price and change. Verity's version should be activity-focused (transactions and volume) rather than price-focused, which is a more differentiated angle given competitors already saturate the price-chart space.

---

## Anti-Patterns to Avoid

These were observed across the reference projects and make crypto dashboards feel unprofessional:

- **Avoid `st.table()` for transaction lists** — use `st.dataframe()` with `hide_index=True`, `use_container_width=True`, and column config for links and number formatting. `st.table()` is static and can't be sorted.
- **Avoid plain Matplotlib charts** — use Plotly throughout. Plotly gives hover tooltips, zoom, and pan for free. Matplotlib outputs look like a university assignment next to TradingView-style interactivity.
- **Avoid full-page auto-refresh** — use `st.fragment` for the live feed and `@st.cache_data(ttl=60)` for database queries so the whole page doesn't re-render every 30 seconds.
- **Avoid exposing raw `0x...` addresses without truncation** — always display as `0xCFFa...0703` in the UI; provide a copy button or Etherscan link icon next to it.
- **Avoid loading all DB rows into memory** — always pass a `LIMIT` and `OFFSET` to database queries when populating the transaction table. The SQLite DB will grow unboundedly with continuous polling.

---

## Quick Wins for V1 Launch (Before the Improvements Above)

If shipping V1 fast is the priority, these three things alone will make it look production-ready:

1. Set the dark theme via `.streamlit/config.toml` (10 minutes)
2. Add the KPI summary row at the top (30 minutes, uses existing `get_stats()`)
3. Format the transaction table with `st.dataframe()` column config — dollar formatting, truncated addresses, Etherscan links as clickable icons (1 hour)

---

*Sources: [streamlit/example-app-crypto-dashboard](https://github.com/streamlit/example-app-crypto-dashboard) · [Jeanfabra/cryptodashboard-streamlit](https://github.com/Jeanfabra/cryptodashboard-streamlit) · [poltys/Streamlit-Cryptocurrencies-Dashboard](https://github.com/poltys/Streamlit-Cryptocurrencies-Dashboard) · [nickgiegerich/streamlit-crypto-dashboard](https://github.com/nickgiegerich/streamlit-crypto-dashboard) · [Moritz — Real-Time Crypto Dashboard (Medium)](https://medium.com/@mlvoss0202/real-time-crypto-dashboard-feature-engineering-pipeline-using-python-uv-ruff-streamlit-201b19c1351a) · [InsightBig — Custom CSS in Streamlit](https://www.insightbig.com/post/creating-a-crypto-dashboard-with-custom-css-in-streamlit) · [Streamlit Docs — Theming 2025](https://docs.streamlit.io/develop/concepts/configuration/theming)*
