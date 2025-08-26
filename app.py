from __future__ import annotations
import io
import os
import pandas as pd
import streamlit as st

from base import (
    clean_series,
    primary_category,
    add_quality_flags,
)
from in_gstin import (
    validate_gstin_series,
    STATE_CODE_MAP,
)
from global_registry import format_check_series
from local_store import new_run_path, save_run, list_runs, load_run

st.set_page_config(page_title="GSTIN / Tax ID Validator", page_icon="🧾", layout="wide")
st.title("GSTIN / Global Tax ID Validator & Analytics")
st.caption("Validate & analyze Indian GSTINs and other country Tax IDs. No database required — runs are saved locally.")

# --- Sidebar: Upload & options ---
st.sidebar.header("Upload & Options")
uploaded_file = st.sidebar.file_uploader("Upload CSV or Excel (.xlsx)", type=["csv", "xlsx"])

encoding = st.sidebar.selectbox("CSV Encoding", ["utf-8", "latin-1", "cp1252", "utf-8-sig"], index=0)
dedup = st.sidebar.checkbox("Deduplicate by (country, cleaned ID)", value=True)

country_col_opt = st.sidebar.text_input("Country column (ISO-2 like IN, DE). Leave blank to set one country for all rows.", value="")
country_override = st.sidebar.text_input("If no country column, set all rows to this country (default IN)", value="IN")
source_label = st.sidebar.text_input("Run label", value="gst_validation")

st.sidebar.markdown("---")
st.sidebar.subheader("Saved Runs")
runs = list_runs()
if runs:
    chosen = st.sidebar.selectbox("Reload a previous run", options=["-- select --"] + [r["name"] for r in runs], index=0)
    if chosen and chosen != "-- select --":
        full_df, valid_df, invalid_df, meta = load_run(os.path.join("runs", chosen))
        st.success(f"Loaded run: {chosen}")
        st.write("**Meta:**", meta)
        st.subheader("Summary (from loaded run)")
        c1, c2, c3, c4, c5 = st.columns(5)
        total_rows = int(meta.get("total_rows", len(full_df)))
        processed = len(full_df)
        distinct_after_dedup = full_df["clean_id"].nunique()
        valid_count = (full_df["category"] == "VALID").sum()
        invalid_count = processed - valid_count
        valid_rate = (valid_count / processed * 100.0) if processed else 0.0
        c1.metric("Rows in file", f"{total_rows:,}")
        c2.metric("Processed after cleaning", f"{processed:,}")
        c3.metric("Distinct after dedup", f"{distinct_after_dedup:,}")
        c4.metric("Valid IDs", f"{valid_count:,}")
        c5.metric("Valid Rate", f"{valid_rate:.2f}%")
        st.subheader("Valid / Invalid (loaded)")
        tv, ti = st.tabs(["✅ Valid", "❌ Invalid"])
        with tv:
            st.dataframe(valid_df, use_container_width=True, height=380)
            if not valid_df.empty:
                buf = io.StringIO()
                valid_df.to_csv(buf, index=False)
                st.download_button("Download Valid (CSV)", buf.getvalue().encode("utf-8"), "valid_ids.csv", "text/csv")
        with ti:
            st.dataframe(invalid_df, use_container_width=True, height=380)
            if not invalid_df.empty:
                buf2 = io.StringIO()
                invalid_df.to_csv(buf2, index=False)
                st.download_button("Download Invalid (CSV)", buf2.getvalue().encode("utf-8"), "invalid_ids.csv", "text/csv")

st.markdown("---")

# --- Ingest ---
df = None
read_err = None
if uploaded_file is not None:
    try:
        if uploaded_file.name.lower().endswith(".csv"):
            try:
                df = pd.read_csv(uploaded_file, encoding=encoding)
            except UnicodeDecodeError:
                uploaded_file.seek(0)
                df = pd.read_csv(uploaded_file, encoding="latin-1")
        else:  # xlsx
            df = pd.read_excel(uploaded_file, engine="openpyxl")
    except Exception as e:
        read_err = str(e)

if read_err:
    st.error(f"Failed to read file: {read_err}")

if df is not None:
    st.success(f"Loaded file with **{len(df):,}** rows and **{len(df.columns)}** columns.")
    with st.expander("Preview (first 20 rows)"):
        st.dataframe(df.head(20), use_container_width=True)

    # Column selection
    id_col = st.selectbox("Select the Tax ID column", options=list(df.columns))
    country_col = None
    if country_col_opt.strip():
        if country_col_opt.strip() not in df.columns:
            st.error(f"Country column '{country_col_opt}' not found.")
            st.stop()
        country_col = country_col_opt.strip()

    # Build working DataFrame
    work = pd.DataFrame()
    work["raw_tax_id"] = df[id_col]
    if country_col:
        work["country"] = df[country_col].astype(str).str.upper().fillna("")
    else:
        work["country"] = country_override.strip().upper()

    # Clean & drop missing
    work["clean_id"] = clean_series(work["raw_tax_id"])
    before = len(work)
    work = work[work["clean_id"] != ""].copy()
    dropped_empty = before - len(work)

    # Dedup if requested
    dup_dropped = 0
    if dedup:
        before2 = len(work)
        work = work.drop_duplicates(subset=["country", "clean_id"]).copy()
        dup_dropped = before2 - len(work)

    # Validation routing
    # Prepare result columns
    work["format_ok"] = False
    work["checksum_ok"] = None
    work["reason"] = ""

    # Split IN vs others
    # mask_in = work["country"] == "IN"
    # if mask_in.any():
    #     gst_df = validate_gstin_series(work.loc[mask_in, "clean_id"])
    #     work.loc[mask_in, "format_ok"] = gst_df["format_ok"].values
    #     work.loc[mask_in, "checksum_ok"] = gst_df["checksum_ok"].values
    #     # Replace reason only when something is wrong (keep empty otherwise)
    #     work.loc[mask_in & (gst_df["reason"] != ""), "reason"] = gst_df["reason"].values
    #     # add useful decoded fields for IN
    #     work.loc[mask_in, "state_code"] = gst_df["state_code"].values
    #     work.loc[mask_in, "state_name"] = gst_df["state_name"].values
    #     work.loc[mask_in, "entity_code"] = gst_df["entity_code"].values


    # Split IN vs others
    mask_in = work["country"] == "IN"
    if mask_in.any():
        gst_df = validate_gstin_series(work.loc[mask_in, "clean_id"])
    idx_in = work.index[mask_in]  # preserve exact row order/positions

    work.loc[idx_in, "format_ok"]   = gst_df["format_ok"].to_numpy()
    work.loc[idx_in, "checksum_ok"] = gst_df["checksum_ok"].to_numpy()
    work.loc[idx_in, "reason"]      = gst_df["reason"].to_numpy()        # <-- key change
    work.loc[idx_in, "state_code"]  = gst_df["state_code"].to_numpy()
    work.loc[idx_in, "state_name"]  = gst_df["state_name"].to_numpy()
    work.loc[idx_in, "entity_code"] = gst_df["entity_code"].to_numpy()

    mask_other = ~mask_in
    if mask_other.any():
        reg = format_check_series(work.loc[mask_other, "country"], work.loc[mask_other, "clean_id"])
        work.loc[mask_other, "format_ok"] = reg["format_ok"].values
        # for non-IN, checksum_ok remains None; set reason if format fails
        work.loc[mask_other & (~reg["format_ok"]), "reason"] = "REGEX_FAIL"
        work.loc[mask_other, "rule_name"] = reg["rule_name"].values

    # Quality flags
    work = add_quality_flags(work, col_clean="clean_id", prefix="q_")

    # Primary category
    work["category"] = [
        primary_category(
            is_missing=False,  # already dropped
            format_ok=fmt,
            checksum_ok=(ck if country == "IN" else None),
            rep=bool(rep),
            seq=bool(seq),
        )
        for fmt, ck, rep, seq, country in zip(
            work["format_ok"].tolist(),
            work["checksum_ok"].tolist(),
            work["q_adjacent_repetition"].tolist(),
            work["q_sequential_any"].tolist(),
            work["country"].tolist(),
        )
    ]

    # Summary
    st.subheader("📊 Summary")
    c1, c2, c3, c4, c5 = st.columns(5)
    total_rows = len(df)
    processed = len(work)
    distinct_after = work[["country", "clean_id"]].drop_duplicates().shape[0]
    valid_count = (work["category"] == "VALID").sum()
    invalid_count = processed - valid_count
    valid_rate = (valid_count / processed * 100.0) if processed else 0.0
    c1.metric("Rows in file", f"{total_rows:,}")
    c2.metric("Processed after cleaning", f"{processed:,}")
    c3.metric("Distinct after dedup", f"{distinct_after:,}" if dedup else "—")
    c4.metric("Valid IDs", f"{valid_count:,}")
    c5.metric("Valid Rate", f"{valid_rate:.2f}%")
    st.caption(f"Dropped empty after cleaning: {dropped_empty:,} | Duplicates dropped: {dup_dropped:,}")

    # Charts
    st.subheader("Insights")
    left, right = st.columns(2)
    with left:
        st.write("Top invalid reasons")
        inv = work[work["category"] != "VALID"]
        if not inv.empty:
            reason_counts = inv["reason"].replace("", "OTHER").value_counts().head(10)
            st.bar_chart(reason_counts)
        else:
            st.info("No invalids.")
    with right:
        st.write("Top states (IN only)")
        if "state_name" in work.columns:
            state_counts = work.loc[work["country"] == "IN", "state_name"].replace("", "UNKNOWN").value_counts().head(10)
            st.bar_chart(state_counts)
        else:
            st.info("No Indian GSTIN rows detected.")

    # Tabs: valid/invalid
    st.subheader("Results")
    tab_v, tab_i, tab_all = st.tabs(["✅ Valid IDs", "❌ Invalid IDs", "📄 Full (processed)"])
    with tab_v:
        valid_df = work[work["category"] == "VALID"].copy()
        st.dataframe(valid_df, use_container_width=True, height=380)
        if not valid_df.empty:
            b = io.StringIO(); valid_df.to_csv(b, index=False)
            st.download_button("Download Valid (CSV)", b.getvalue().encode("utf-8"), "valid_ids.csv", "text/csv")
    with tab_i:
        invalid_df = work[work["category"] != "VALID"].copy()
        st.dataframe(invalid_df, use_container_width=True, height=380)
        if not invalid_df.empty:
            b2 = io.StringIO(); invalid_df.to_csv(b2, index=False)
            st.download_button("Download Invalid (CSV)", b2.getvalue().encode("utf-8"), "invalid_ids.csv", "text/csv")
    with tab_all:
        st.dataframe(work, use_container_width=True, height=420)
        b3 = io.StringIO(); work.to_csv(b3, index=False)
        st.download_button("Download Processed (CSV)", b3.getvalue().encode("utf-8"), "processed_all.csv", "text/csv")

    # Save run
    st.subheader("💾 Save Run")
    if st.button("Save to ./runs"):
        root = new_run_path(source_label)
        meta = {
            "total_rows": total_rows,
            "processed": processed,
            "distinct_after_dedup": distinct_after,
            "valid_count": int(valid_count),
            "invalid_count": int(invalid_count),
            "valid_rate": valid_rate,
            "dedup": bool(dedup),
            "id_column": id_col,
            "country_column": country_col or "",
            "country_override": (country_override if not country_col else ""),
        }
        valid_df = work[work["category"] == "VALID"].copy()
        invalid_df = work[work["category"] != "VALID"].copy()
        save_run(root, work, valid_df, invalid_df, meta)
        st.success(f"Saved run at: {root}")

else:
    st.info("Upload a CSV or Excel file from the sidebar to begin.")
