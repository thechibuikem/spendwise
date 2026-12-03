"""
SpendWise AI — Streamlit UI
===========================

Tabs
----
1. Upload       — CSV upload, validation, preview, confirm to DB
2. Transactions — View all transactions, correct categories inline
3. Chat         — Ask questions; AI answers via tool calls only
4. Anomalies    — Unusual transactions and spending jumps
5. Tips         — Traceable recommendations

Run:
    streamlit run app.py
"""

from __future__ import annotations

import io
import os
from typing import Any

import pandas as pd
import streamlit as st

from spendwise.db import (
    VALID_CATEGORIES,
    clear_transactions,
    fetch_all,
    has_transactions,
    init_db,
    insert_transactions,
    update_category,
    Transaction,
)
from spendwise.categorizer import categorize
from spendwise.anomaly import detect

from spendwise.recommendations import generate
from spendwise.chat import run_chat

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="SpendWise AI",
    page_icon="₦",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ---------------------------------------------------------------------------
# DB init
# ---------------------------------------------------------------------------

init_db()

# ---------------------------------------------------------------------------
# Provider selection (sidebar)
# ---------------------------------------------------------------------------

with st.sidebar:
    st.title("⚙️ Settings")
    provider_choice = st.radio(
        "AI Provider",
        ["Mock (offline)", "Amazon Bedrock"],
        index=0,
        help="Use Mock for demos without AWS credentials.",
    )

    if provider_choice == "Amazon Bedrock":
        bedrock_region = st.text_input("AWS Region", value="us-east-1")
        bedrock_model = st.text_input(
            "Model ID",
            value="anthropic.claude-3-sonnet-20240229-v1:0",
        )
    else:
        bedrock_region = "us-east-1"
        bedrock_model = ""

    st.divider()
    st.caption("SpendWise AI · Nigerian University Edition")


@st.cache_resource
def _get_provider(choice: str, region: str, model: str):
    if choice == "Amazon Bedrock":
        from spendwise.ai.bedrock import BedrockProvider
        return BedrockProvider(model_id=model, region=region)
    from spendwise.ai.mock import MockProvider
    return MockProvider()


provider = _get_provider(provider_choice, bedrock_region, bedrock_model)

# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------

tab_upload, tab_transactions, tab_chat, tab_anomalies, tab_tips = st.tabs([
    "📤 Upload",
    "📋 Transactions",
    "💬 Chat",
    "🚨 Anomalies",
    "💡 Tips",
])


# ============================================================
# TAB 1 — Upload
# ============================================================

with tab_upload:
    st.header("Upload Transactions")
    st.markdown(
        "Upload a CSV with columns **`date`**, **`description`**, **`amount`** (Naira). "
        "Categories are assigned automatically and can be corrected on the Transactions tab."
    )

    uploaded = st.file_uploader("Choose a CSV file", type=["csv"])

    if uploaded is not None:
        # ── Parse ─────────────────────────────────────────────────────────
        errors: list[str] = []
        preview_df: pd.DataFrame | None = None

        try:
            raw = pd.read_csv(uploaded)
        except Exception as e:
            st.error(f"Could not read the file as CSV: {e}")
            raw = pd.DataFrame()

        if not raw.empty:
            # Normalise column names: lowercase, strip spaces
            raw.columns = [c.strip().lower() for c in raw.columns]

            required = {"date", "description", "amount"}
            missing = required - set(raw.columns)
            if missing:
                errors.append(
                    f"Missing column(s): **{', '.join(sorted(missing))}**. "
                    f"Found: `{', '.join(raw.columns)}`."
                )
            else:
                rows_ok: list[Transaction] = []
                row_errors: list[str] = []

                for idx, row in raw.iterrows():
                    lineno = int(idx) + 2  # 1-indexed, header is row 1
                    try:
                        amount_raw = str(row["amount"]).replace(",", "").replace("₦", "").strip()
                        amount = float(amount_raw)
                        if amount <= 0:
                            raise ValueError("Amount must be positive.")
                        t = Transaction(
                            date=str(row["date"]).strip(),
                            description=str(row["description"]).strip(),
                            amount=amount,
                            category=categorize(str(row["description"]).strip()),
                        )
                        rows_ok.append(t)
                    except Exception as e:
                        row_errors.append(f"Row {lineno}: {e}")

                if row_errors:
                    errors.extend(row_errors[:10])
                    if len(row_errors) > 10:
                        errors.append(f"… and {len(row_errors) - 10} more row errors.")

                if rows_ok:
                    preview_df = pd.DataFrame([
                        {
                            "Date": t.date,
                            "Description": t.description,
                            "Amount (₦)": f"₦{t.amount:,.2f}",
                            "Category": t.category,
                        }
                        for t in rows_ok
                    ])
                    st.session_state["_pending_rows"] = rows_ok

        # ── Show errors ───────────────────────────────────────────────────
        if errors:
            for e in errors:
                st.error(e)

        # ── Preview ───────────────────────────────────────────────────────
        if preview_df is not None:
            total = sum(t.amount for t in st.session_state["_pending_rows"])
            st.success(
                f"Parsed **{len(preview_df)}** valid transactions · "
                f"Total: **₦{total:,.2f}**"
            )
            st.dataframe(preview_df, use_container_width=True, height=300)

            col1, col2 = st.columns([1, 1])
            with col1:
                replace = st.checkbox(
                    "Replace existing transactions", value=True,
                    help="Uncheck to append instead of overwriting."
                )
            with col2:
                if st.button("✅ Confirm & Save", type="primary"):
                    if replace:
                        clear_transactions()
                    insert_transactions(st.session_state["_pending_rows"])
                    st.session_state.pop("_pending_rows", None)
                    # Reset chat history when new data is loaded
                    st.session_state["chat_history"] = []
                    st.session_state["chat_messages"] = []
                    st.success("Transactions saved! Switch to the other tabs to explore.")
                    st.balloons()

    else:
        # Show sample format hint
        st.info("No file selected.")
        with st.expander("Show expected CSV format"):
            sample = pd.DataFrame({
                "date": ["2026-10-01", "2026-10-02"],
                "description": ["Cafeteria lunch", "MTN data subscription"],
                "amount": [850, 2000],
            })
            st.dataframe(sample, use_container_width=True)
            csv_bytes = sample.to_csv(index=False).encode()
            st.download_button(
                "Download sample CSV",
                data=csv_bytes,
                file_name="sample_transactions.csv",
                mime="text/csv",
            )


# ============================================================
# TAB 2 — Transactions
# ============================================================

with tab_transactions:
    st.header("Your Transactions")

    if not has_transactions():
        st.info("No transactions yet. Upload a CSV on the Upload tab.")
    else:
        df = fetch_all()

        # ── Summary strip ─────────────────────────────────────────────────
        col1, col2, col3 = st.columns(3)
        col1.metric("Total transactions", len(df))
        col2.metric("Total spent", f"₦{df['amount'].sum():,.0f}")
        col3.metric("Date range", f"{df['date'].min().strftime('%d %b')} – {df['date'].max().strftime('%d %b %Y')}")

        st.divider()

        # ── Category filter ───────────────────────────────────────────────
        all_cats = ["All"] + sorted(df["category"].unique().tolist())
        chosen_cat = st.selectbox("Filter by category", all_cats, index=0)
        view = df if chosen_cat == "All" else df[df["category"] == chosen_cat]

        # ── Editable table ────────────────────────────────────────────────
        st.markdown("**Correct a category:** select a row, then choose a new category below.")

        display = view[["id", "date", "description", "amount", "category"]].copy()
        display["date"] = display["date"].dt.strftime("%d %b %Y")
        display["amount"] = display["amount"].apply(lambda x: f"₦{x:,.2f}")

        event = st.dataframe(
            display,
            use_container_width=True,
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="tx_table",
        )

        selected_rows = event.selection.get("rows", [])
        if selected_rows:
            row_idx = selected_rows[0]
            selected_id = int(view.iloc[row_idx]["id"])
            current_cat = view.iloc[row_idx]["category"]
            st.markdown(f"**Selected:** {view.iloc[row_idx]['description']} · current category: `{current_cat}`")

            new_cat = st.selectbox(
                "New category",
                sorted(VALID_CATEGORIES),
                index=sorted(VALID_CATEGORIES).index(current_cat),
                key="cat_select",
            )
            if st.button("Save category change"):
                update_category(selected_id, new_cat)
                st.success(f"Updated to **{new_cat}**.")
                st.rerun()


# ============================================================
# TAB 3 — Chat
# ============================================================

with tab_chat:
    st.header("Ask SpendWise")
    st.caption(
        "The assistant answers only by calling real data tools — it never invents numbers."
    )

    if not has_transactions():
        st.info("Upload transactions first so the assistant has data to work with.")
    else:
        # ── Init session state ────────────────────────────────────────────
        if "chat_history" not in st.session_state:
            st.session_state["chat_history"] = []     # Bedrock message history
        if "chat_messages" not in st.session_state:
            st.session_state["chat_messages"] = []    # UI display pairs

        # ── Render past messages ──────────────────────────────────────────
        for msg in st.session_state["chat_messages"]:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

        # ── Suggested questions ───────────────────────────────────────────
        if not st.session_state["chat_messages"]:
            st.markdown("**Try asking:**")
            suggestions = [
                "How much did I spend this month?",
                "Show my spending breakdown",
                "What are my top 5 transactions?",
                "What's my average daily spend?",
                "How much did I spend on food?",
            ]
            cols = st.columns(len(suggestions))
            for col, q in zip(cols, suggestions):
                if col.button(q, key=f"sug_{q}"):
                    st.session_state["_pending_question"] = q
                    st.rerun()

        # Handle suggestion button click
        if "_pending_question" in st.session_state:
            user_input = st.session_state.pop("_pending_question")
        else:
            user_input = st.chat_input("Ask about your spending…")

        if user_input:
            # Show user message immediately
            with st.chat_message("user"):
                st.markdown(user_input)
            st.session_state["chat_messages"].append(
                {"role": "user", "content": user_input}
            )

            # Run the tool-call loop
            with st.chat_message("assistant"):
                with st.spinner("Thinking…"):
                    reply, st.session_state["chat_history"] = run_chat(
                        user_message=user_input,
                        history=st.session_state["chat_history"],
                        provider=provider,
                    )
                st.markdown(reply)

            st.session_state["chat_messages"].append(
                {"role": "assistant", "content": reply}
            )

        # Clear chat button
        if st.session_state["chat_messages"]:
            if st.button("🗑️ Clear chat", key="clear_chat"):
                st.session_state["chat_history"] = []
                st.session_state["chat_messages"] = []
                st.rerun()


# ============================================================
# TAB 4 — Anomalies
# ============================================================

with tab_anomalies:
    st.header("Unusual Activity")
    st.markdown(
        "SpendWise flags two types of anomalies — click any item to see the rule used."
    )

    if not has_transactions():
        st.info("Upload transactions first.")
    else:
        df = fetch_all()
        flags = detect(df)

        if not flags:
            st.success("No anomalies detected in your current data.")
        else:
            for flag in flags:
                icon = "🔴" if flag.rule == "z_score_outlier" else "📈"
                rule_label = (
                    "Rule: Z-score outlier (>2.5 std above category mean)"
                    if flag.rule == "z_score_outlier"
                    else "Rule: Week-over-week spending jump (>50% increase)"
                )
                with st.expander(f"{icon} {flag.description}"):
                    st.caption(rule_label)
                    if flag.transaction_ids:
                        affected = df[df["id"].isin(flag.transaction_ids)][
                            ["date", "description", "amount", "category"]
                        ].copy()
                        affected["date"] = affected["date"].dt.strftime("%d %b %Y")
                        affected["amount"] = affected["amount"].apply(
                            lambda x: f"₦{x:,.2f}"
                        )
                        st.dataframe(affected, use_container_width=True, hide_index=True)


# ============================================================
# TAB 5 — Tips
# ============================================================

with tab_tips:
    st.header("Spending Recommendations")
    st.markdown(
        "Every number here traces back to your actual transactions."
    )

    if not has_transactions():
        st.info("Upload transactions first.")
    else:
        recs = generate()
        if not recs:
            st.info("Not enough data to generate recommendations yet.")
        else:
            for i, rec in enumerate(recs, 1):
                with st.container(border=True):
                    col_icon, col_text = st.columns([0.08, 0.92])
                    col_icon.markdown(f"### {i}")
                    col_text.markdown(f"**{rec.title}**")
                    st.markdown(rec.message)

                    if rec.savings and rec.savings > 0:
                        st.markdown(
                            f"💰 Potential saving: **₦{rec.savings:,.0f}/month**"
                        )

                    with st.expander("Show source data"):
                        if rec.source_data:
                            for k, v in rec.source_data.items():
                                st.markdown(f"- **{k}:** {v}")
