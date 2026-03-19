"""
dashboard/app.py - Streamlit dashboard for Verity whale intelligence platform.

WHY STREAMLIT?
  Streamlit lets you build interactive web dashboards in pure Python - no
  HTML, CSS, or JavaScript needed. Every time a user interacts with a widget
  (slider, dropdown), Streamlit reruns the entire script from top to bottom
  with the new values. Think of it like a reactive spreadsheet.

Run with:
  streamlit run dashboard/app.py
  (must be run from the verity/ directory)
"""

import sys
import time
import subprocess
from pathlib import Path
from datetime import datetime, timezone, timedelta

# Add the project root (verity/) to sys.path so "from src.database import ..."
# works correctly. __file__ is dashboard/app.py, so .parent.parent is verity/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# ── Page config MUST be the very first Streamlit call in the script ────────────
st.set_page_config(
    page_title="Verity - Whale Intelligence",
    page_icon="👁",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Import our own modules AFTER sys.path is set up
from src.database import init_db, get_recent, get_stats
from src import config

# ── Global CSS styling ─────────────────────────────────────────────────────────
# We inject raw CSS to override Streamlit's default light theme and hide its
# default menu/footer that appears in the top-right corner.
st.markdown("""
<style>
    /* Dark background for the entire app */
    .stApp {
        background-color: #0e0e1a;
        color: #ffffff;
    }

    /* Hide Streamlit's hamburger menu and footer */
    #MainMenu { visibility: hidden; }
    footer { visibility: hidden; }
    header { visibility: hidden; }

    /* Metric card styling */
    [data-testid="metric-container"] {
        background-color: #1a1a2e;
        border: 1px solid #2a2a4a;
        border-radius: 8px;
        padding: 16px;
    }

    /* Purple accent on metric labels */
    [data-testid="metric-container"] label {
        color: #7F77DD !important;
        font-weight: 600;
    }

    /* Sidebar background */
    [data-testid="stSidebar"] {
        background-color: #12122a;
    }

    /* Make dataframes dark */
    .stDataFrame {
        background-color: #1a1a2e;
    }

    /* Section headers */
    .section-header {
        color: #7F77DD;
        font-size: 1.1rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        margin-top: 1.5rem;
        margin-bottom: 0.5rem;
        border-bottom: 1px solid #2a2a4a;
        padding-bottom: 4px;
    }

    /* Direction badge styling */
    .badge-in {
        background-color: #1a3a2a;
        color: #4ade80;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.75rem;
        font-weight: 700;
    }
    .badge-out {
        background-color: #3a1a1a;
        color: #f87171;
        padding: 2px 8px;
        border-radius: 4px;
        font-size: 0.75rem;
        font-weight: 700;
    }
</style>
""", unsafe_allow_html=True)


# ── Initialise database ────────────────────────────────────────────────────────

@st.cache_resource
def setup_database() -> None:
    """
    Initialise the database connection once for the entire Streamlit session.

    @st.cache_resource means this function runs only ONCE when the app first
    loads, not on every rerun. This is important because creating a DB engine
    is expensive and we don't want a new connection pool on every page refresh.
    """
    db_path = Path(__file__).resolve().parent.parent / "data" / "verity.db"
    init_db(str(db_path))


setup_database()


# ── Data loading helpers ───────────────────────────────────────────────────────

def load_transactions(limit: int = 1000) -> pd.DataFrame:
    """
    Fetch recent transactions from the DB and return as a pandas DataFrame.

    We convert the SQLAlchemy ORM objects to a plain DataFrame so we can
    use pandas for filtering, grouping, and sorting in the dashboard.

    Args:
        limit: Max number of rows to load from the database.

    Returns:
        DataFrame with one row per transaction, or empty DataFrame if DB is empty.
    """
    rows = get_recent(limit=limit)
    if not rows:
        return pd.DataFrame()

    data = []
    for tx in rows:
        data.append({
            "time":           tx.timestamp,
            "wallet_label":   tx.wallet_label,
            "wallet_address": tx.wallet_address,
            "direction":      tx.direction.upper(),
            "token":          tx.token_symbol,
            "amount_native":  tx.amount_native,
            "amount_usd":     tx.amount_usd,
            "tx_hash":        tx.tx_hash,
            "explorer_url":   tx.explorer_url,
            "chain":          tx.chain,
        })

    df = pd.DataFrame(data)

    # Ensure timestamp is timezone-aware UTC for consistent comparisons
    if not df.empty and df["time"].dtype == "object":
        df["time"] = pd.to_datetime(df["time"], utc=True)
    elif not df.empty:
        df["time"] = pd.to_datetime(df["time"], utc=True)

    return df


def format_usd(value: float) -> str:
    """Return a dollar-formatted string like '$1,234,567'."""
    return f"${value:,.0f}"


def shorten_address(address: str) -> str:
    """Shorten '0xabcdef...123456' to '0xabcd...3456' for display."""
    if not address or len(address) < 10:
        return address
    return f"{address[:6]}...{address[-4:]}"


def format_timestamp(ts) -> str:
    """Convert a datetime to 'Mar 19, 2026 14:28' readable format."""
    if ts is None:
        return ""
    if hasattr(ts, "strftime"):
        return ts.strftime("%b %d, %Y %H:%M")
    return str(ts)


# ── Header ─────────────────────────────────────────────────────────────────────

col_logo, col_time = st.columns([3, 1])

with col_logo:
    st.markdown(
        "<h1 style='color:#7F77DD; margin-bottom:0; font-size:2.5rem;'>"
        "👁 VERITY</h1>",
        unsafe_allow_html=True,
    )
    st.markdown(
        "<p style='color:#888; margin-top:0; font-size:0.95rem;'>"
        "The truth is on-chain.</p>",
        unsafe_allow_html=True,
    )

with col_time:
    st.markdown("<br>", unsafe_allow_html=True)
    now_str = datetime.now(timezone.utc).strftime("%b %d, %Y %H:%M UTC")
    st.markdown(
        f"<p style='color:#888; text-align:right; font-size:0.85rem;'>"
        f"Last updated<br><strong style='color:#fff'>{now_str}</strong></p>",
        unsafe_allow_html=True,
    )

st.markdown(
    "<hr style='border:none; border-top:1px solid #2a2a4a; margin:0.5rem 0 1.5rem 0;'>",
    unsafe_allow_html=True,
)


# ── Load data ──────────────────────────────────────────────────────────────────

df_all = load_transactions(limit=1000)
is_empty = df_all.empty

if is_empty:
    st.warning(
        "No data yet — run the monitor first.\n\n"
        "```\npython -m src.monitor --test\n```",
        icon="⚠️",
    )


# ── Stats row ─────────────────────────────────────────────────────────────────

st.markdown("<div class='section-header'>Overview</div>", unsafe_allow_html=True)

stats = get_stats()
m1, m2, m3, m4 = st.columns(4)

with m1:
    st.metric(
        label="Total Transactions",
        value=f"{stats['total_count']:,}" if not is_empty else "0",
    )

with m2:
    vol = stats["total_volume_usd"] or 0
    st.metric(
        label="Total Volume",
        value=format_usd(vol) if not is_empty else "$0",
    )

with m3:
    label_24h = stats.get("most_active_label_24h") or "—"
    addr_24h  = stats.get("most_active_wallet_24h") or ""
    display   = label_24h if label_24h != addr_24h else shorten_address(addr_24h)
    st.metric(label="Most Active Whale (24h)", value=display if not is_empty else "—")

with m4:
    unique_wallets = df_all["wallet_address"].nunique() if not is_empty else 0
    st.metric(label="Unique Wallets Tracked", value=str(unique_wallets))


# ── Sidebar filters ────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown(
        "<h2 style='color:#7F77DD; font-size:1.1rem;'>Filters</h2>",
        unsafe_allow_html=True,
    )

    # Collect filter options from the loaded data
    all_tokens = (
        sorted(df_all["token"].dropna().unique().tolist()) if not is_empty else []
    )
    token_options = ["All"] + all_tokens

    all_wallets = (
        sorted(df_all["wallet_label"].dropna().unique().tolist()) if not is_empty else []
    )
    wallet_options = ["All"] + all_wallets

    selected_token = st.selectbox("Token", token_options, index=0)
    selected_direction = st.selectbox("Direction", ["Both", "IN", "OUT"], index=0)
    selected_wallet = st.selectbox("Wallet", wallet_options, index=0)

    min_usd = st.slider(
        "Min USD Value",
        min_value=100_000,
        max_value=10_000_000,
        value=100_000,
        step=100_000,
        format="$%d",
    )

    if st.button("Reset Filters", use_container_width=True):
        # Streamlit reruns the script on any widget interaction.
        # Setting query params forces a clean rerun with defaults.
        st.rerun()

    st.markdown("<hr style='border-top:1px solid #2a2a4a;'>", unsafe_allow_html=True)

    # ── Run monitor button ─────────────────────────────────────────────────────
    st.markdown(
        "<p style='color:#7F77DD; font-weight:700; font-size:0.9rem;'>"
        "Monitor Control</p>",
        unsafe_allow_html=True,
    )
    if st.button("Run Monitor (--test)", use_container_width=True):
        # subprocess.run() launches python -m src.monitor --test as a child
        # process. We capture its output to show in the dashboard.
        project_root = str(Path(__file__).resolve().parent.parent)
        with st.spinner("Running monitor poll..."):
            result = subprocess.run(
                [sys.executable, "-m", "src.monitor", "--test"],
                cwd=project_root,
                capture_output=True,
                text=True,
                timeout=120,
            )
        if result.returncode == 0:
            st.success("Monitor ran successfully.")
        else:
            st.error("Monitor exited with an error.")
        if result.stdout:
            st.code(result.stdout[-2000:], language=None)   # last 2000 chars
        if result.stderr:
            st.code(result.stderr[-1000:], language=None)
        # Rerun so the transaction feed reflects any new data
        st.rerun()


# ── Apply filters ──────────────────────────────────────────────────────────────

df = df_all.copy() if not is_empty else pd.DataFrame()

if not df.empty:
    if selected_token != "All":
        df = df[df["token"] == selected_token]
    if selected_direction != "Both":
        df = df[df["direction"] == selected_direction]
    if selected_wallet != "All":
        df = df[df["wallet_label"] == selected_wallet]
    df = df[df["amount_usd"] >= min_usd]


# ── Live transaction feed ──────────────────────────────────────────────────────

st.markdown(
    "<div class='section-header'>Live Transaction Feed</div>",
    unsafe_allow_html=True,
)

if df.empty:
    st.info("No transactions match the current filters.")
else:
    # Build a display DataFrame with nicely formatted columns
    display_df = df.head(50).copy()

    # Format each column for human readability
    display_df["Time"]         = display_df["time"].apply(format_timestamp)
    display_df["Wallet"]       = display_df["wallet_label"]
    display_df["Dir"]          = display_df["direction"]
    display_df["Token"]        = display_df["token"]
    display_df["Amount"]       = display_df.apply(
        lambda r: f"{r['amount_native']:,.4f} {r['token']}", axis=1
    )
    display_df["USD Value"]    = display_df["amount_usd"].apply(format_usd)
    display_df["Tx Hash"]      = display_df["tx_hash"].apply(
        lambda h: f"{h[:8]}...{h[-6:]}" if h else ""
    )
    display_df["Explorer"]     = display_df["explorer_url"]

    # Color-coded direction badges via HTML
    def direction_badge(d: str) -> str:
        """Return an HTML badge colored green for IN, red for OUT."""
        if d == "IN":
            return "<span class='badge-in'>IN</span>"
        return "<span class='badge-out'>OUT</span>"

    display_df["Direction"] = display_df["Dir"].apply(direction_badge)

    # Build a clickable link for each transaction hash
    display_df["Transaction"] = display_df.apply(
        lambda r: f"<a href='{r['Explorer']}' target='_blank' "
                  f"style='color:#7F77DD;'>{r['Tx Hash']}</a>",
        axis=1,
    )

    # Render the table as HTML so badges and links work
    table_html = display_df[
        ["Time", "Wallet", "Direction", "Token", "Amount", "USD Value", "Transaction"]
    ].to_html(
        escape=False,
        index=False,
        classes="",
        border=0,
    )

    # Wrap in a styled container
    st.markdown(
        f"""
        <div style='
            background:#1a1a2e;
            border:1px solid #2a2a4a;
            border-radius:8px;
            padding:12px;
            overflow-x:auto;
            font-size:0.82rem;
        '>
        <style>
            table {{ width:100%; border-collapse:collapse; color:#e0e0e0; }}
            th {{ color:#7F77DD; font-weight:700; text-align:left;
                  padding:6px 12px; border-bottom:1px solid #2a2a4a; }}
            td {{ padding:5px 12px; border-bottom:1px solid #1e1e38; }}
            tr:hover td {{ background-color:#22223a; }}
        </style>
        {table_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


# ── Charts ─────────────────────────────────────────────────────────────────────

st.markdown(
    "<div class='section-header'>Analytics</div>",
    unsafe_allow_html=True,
)

chart_left, chart_right = st.columns(2)

PLOTLY_DARK = dict(
    paper_bgcolor="#1a1a2e",
    plot_bgcolor="#1a1a2e",
    font_color="#e0e0e0",
    colorway=["#7F77DD", "#4ade80", "#f87171", "#60a5fa", "#fbbf24"],
)

with chart_left:
    st.markdown(
        "<p style='color:#7F77DD; font-weight:700; margin-bottom:4px;'>"
        "Volume by Token (USD)</p>",
        unsafe_allow_html=True,
    )
    if df.empty:
        st.info("No data to display.")
    else:
        token_vol = (
            df.groupby("token")["amount_usd"]
            .sum()
            .sort_values(ascending=False)
            .head(10)
            .reset_index()
        )
        token_vol.columns = ["Token", "Total USD Volume"]

        fig_bar = px.bar(
            token_vol,
            x="Token",
            y="Total USD Volume",
            color="Token",
            color_discrete_sequence=["#7F77DD"],
        )
        fig_bar.update_layout(
            **PLOTLY_DARK,
            showlegend=False,
            margin=dict(l=0, r=0, t=10, b=0),
            height=320,
            yaxis_tickprefix="$",
            yaxis_tickformat=",.0f",
            xaxis_title="",
            yaxis_title="Volume (USD)",
        )
        fig_bar.update_traces(marker_color="#7F77DD")
        st.plotly_chart(fig_bar, use_container_width=True)

with chart_right:
    st.markdown(
        "<p style='color:#7F77DD; font-weight:700; margin-bottom:4px;'>"
        "Transaction Count — Last 24 Hours</p>",
        unsafe_allow_html=True,
    )
    if df_all.empty:
        st.info("No data to display.")
    else:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        df_24h = df_all[df_all["time"] >= cutoff].copy()

        if df_24h.empty:
            st.info("No transactions in the last 24 hours.")
        else:
            # Floor each timestamp to the nearest hour for grouping
            df_24h["hour"] = df_24h["time"].dt.floor("h")
            hourly = (
                df_24h.groupby("hour")
                .size()
                .reset_index(name="count")
                .sort_values("hour")
            )

            fig_line = px.line(
                hourly,
                x="hour",
                y="count",
                markers=True,
            )
            fig_line.update_layout(
                **PLOTLY_DARK,
                margin=dict(l=0, r=0, t=10, b=0),
                height=320,
                xaxis_title="Hour (UTC)",
                yaxis_title="Transactions",
            )
            fig_line.update_traces(
                line_color="#7F77DD",
                marker=dict(color="#7F77DD", size=6),
            )
            st.plotly_chart(fig_line, use_container_width=True)


# ── Whale leaderboard ──────────────────────────────────────────────────────────

st.markdown(
    "<div class='section-header'>Whale Leaderboard</div>",
    unsafe_allow_html=True,
)

if df_all.empty:
    st.info("No data yet.")
else:
    leaderboard = (
        df_all.groupby(["wallet_address", "wallet_label"])
        .agg(
            tx_count=("tx_hash", "count"),
            total_volume_usd=("amount_usd", "sum"),
            last_active=("time", "max"),
        )
        .reset_index()
        .sort_values("total_volume_usd", ascending=False)
        .head(10)
    )

    leaderboard["Wallet Label"]      = leaderboard["wallet_label"]
    leaderboard["Tx Count"]          = leaderboard["tx_count"]
    leaderboard["Total Volume"]      = leaderboard["total_volume_usd"].apply(format_usd)
    leaderboard["Last Active"]       = leaderboard["last_active"].apply(format_timestamp)

    lb_display = leaderboard[["Wallet Label", "Tx Count", "Total Volume", "Last Active"]]

    lb_html = lb_display.to_html(escape=False, index=False, border=0)

    st.markdown(
        f"""
        <div style='
            background:#1a1a2e;
            border:1px solid #2a2a4a;
            border-radius:8px;
            padding:12px;
            font-size:0.85rem;
        '>
        <style>
            table {{ width:100%; border-collapse:collapse; color:#e0e0e0; }}
            th {{ color:#7F77DD; font-weight:700; text-align:left;
                  padding:6px 12px; border-bottom:1px solid #2a2a4a; }}
            td {{ padding:6px 12px; border-bottom:1px solid #1e1e38; }}
            tr:hover td {{ background-color:#22223a; }}
        </style>
        {lb_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


# ── Auto-refresh ───────────────────────────────────────────────────────────────
# After all content is rendered, we pause for 60 seconds and then call
# st.rerun() to reload the entire page with fresh data from the database.
# This is Streamlit's recommended auto-refresh pattern - no extra packages needed.
# The countdown shows in the sidebar so the user knows when the next refresh is.

with st.sidebar:
    st.markdown("<hr style='border-top:1px solid #2a2a4a;'>", unsafe_allow_html=True)
    countdown_placeholder = st.empty()

REFRESH_INTERVAL = 60  # seconds

for remaining in range(REFRESH_INTERVAL, 0, -1):
    countdown_placeholder.markdown(
        f"<p style='color:#555; font-size:0.8rem; text-align:center;'>"
        f"Auto-refresh in {remaining}s</p>",
        unsafe_allow_html=True,
    )
    time.sleep(1)

st.rerun()
