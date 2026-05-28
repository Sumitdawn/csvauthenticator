import os
from math import floor
from typing import List, Optional

import pandas as pd
from pandas.io.formats.style import Styler
import plotly.express as px
import streamlit as st

from analytics.correlation import calculate_correlation_summary
from analytics.eda import generate_eda_summary
from database import get_upload_history, init_db, save_upload_history
from logger import get_logger
from validator.engine import validate_csv_source
from visualizations.charts import (
    plot_boxplot,
    plot_correlation_heatmap,
    plot_histogram,
    plot_missing_heatmap,
    plot_scatter,
    plot_value_distribution,
    plot_duplicate_analysis,
)
from services import insights as insights_service
from utils.dataframe_utils import format_bytes, paginate_dataframe

logger = get_logger(__name__)
PAGE_TITLE = "Enterprise Data Quality & Analytics Platform"
PAGE_DESCRIPTION = "A scalable intelligent platform for CSV validation, EDA, correlation analysis, and data quality reporting."

st.set_page_config(page_title=PAGE_TITLE, layout="wide")
init_db()
if "saved_signatures" not in st.session_state:
    st.session_state["saved_signatures"] = set()


def _load_custom_style() -> None:
    style_path = os.path.join(os.path.dirname(__file__), "assets", "style.css")
    if os.path.exists(style_path):
        with open(style_path, "r", encoding="utf-8") as style_file:
            st.markdown(f"<style>{style_file.read()}</style>", unsafe_allow_html=True)


def _render_header() -> None:
    st.markdown("# Enterprise Data Quality & Analytics Platform")
    st.markdown(PAGE_DESCRIPTION)


def _render_kpi_cards(metrics: dict, eda_summary: dict) -> None:
    cols = st.columns(6)
    cols[0].metric("Rows", metrics.get("row_count", 0))
    cols[1].metric("Columns", metrics.get("column_count", 0))
    cols[2].metric("Missing", metrics.get("missing_count", 0))
    cols[3].metric("Duplicates", metrics.get("duplicate_count", 0))
    cols[4].metric("Quality", metrics.get("quality_score", 0.0))
    cols[5].metric("Memory", format_bytes(eda_summary.get("memory_usage_bytes", 0)))


def _render_file_summary(file_info: dict) -> None:
    with st.expander("Dataset metadata", expanded=False):
        st.markdown(
            f"""
**Filename:** {file_info.get('filename')}  
**Source:** {file_info.get('source')}  
**Size:** {format_bytes(file_info.get('file_size', 0))}  
**Timestamp:** {file_info.get('timestamp')}  
**Corrupted rows:** {file_info.get('corrupted_rows', 0)}
""",
            unsafe_allow_html=True,
        )


def _render_schema_summary(schema: dict) -> None:
    if not schema:
        return
    st.write("### Schema distribution")
    fig = plot_value_distribution(
        pd.DataFrame(list(schema.get("type_distribution", {}).items()), columns=["Type", "Count"]), "Type"
    )
    if fig is not None:
        st.plotly_chart(fig, use_container_width=True)


def _format_error_table(errors_df: pd.DataFrame) -> pd.DataFrame:
    if errors_df.empty:
        return errors_df
    formatted = errors_df.copy()
    formatted = formatted.rename(
        columns={
            "row_number": "Row Number",
            "column_name": "Column Name",
            "error_type": "Error Type",
            "description": "Problem Description",
            "suggested_fix": "Suggested Fix",
        }
    )
    return formatted[["Row Number", "Column Name", "Error Type", "Problem Description", "Suggested Fix"]]


def _row_issue_summary(errors_df: pd.DataFrame) -> pd.DataFrame:
    if errors_df.empty:
        return pd.DataFrame(columns=["Row Number", "Issue Count", "Issue Summary"])
    summary = (
        errors_df.groupby("row_number")
        .agg(
            issue_count=("error_type", "count"),
            issue_summary=("description", lambda values: "; ".join(values.unique()[:2]))
        )
        .reset_index()
    )
    summary = summary.rename(columns={"row_number": "Row Number", "issue_count": "Issue Count", "issue_summary": "Issue Summary"})
    summary["Issue Summary"] = summary["Issue Summary"].astype(str)
    return summary


def _highlight_error_cells(frame: pd.DataFrame, errors_df: pd.DataFrame) -> Styler:
    if errors_df.empty:
        return frame.style

    error_positions = {(int(row), col) for row, col in zip(errors_df["row_number"], errors_df["column_name"]) if col in frame.columns}

    def highlight_row(row: pd.Series) -> List[str]:
        original_row = int(row.get("__original_row__", -1))
        return [
            "background-color: #fdecea" if (original_row, col) in error_positions else ""
            for col in row.index
        ]

    return frame.style.apply(highlight_row, axis=1)


def _render_insights(result: dict, frame: pd.DataFrame, eda_summary: dict, correlation_summary: dict) -> None:
    report = insights_service.generate_insights(eda_summary, result, correlation_summary)
    score = result["metrics"].get("quality_score", 0)
    status = report.get("overall_status", "Review needed")

    st.write("## Executive summary")
    cols = st.columns([2, 1, 2, 2])
    cols[0].metric("Health score", f"{score}%")
    cols[1].metric("Status", status)
    cols[2].markdown(f"**Condition**\n\n{report.get('condition_summary', 'A brief dataset condition summary is not available.')}" )
    cols[3].markdown(
        f"**Top issue**\n\n{report['top_problems'][0]['title'] if report.get('top_problems') else 'No major issues detected.'}"
    )

    if report.get("top_problems"):
        st.write("### Key problems")
        for problem in report.get("top_problems")[:3]:
            severity = problem.get("severity", "Medium")
            st.markdown(f"- **{problem['title']}** ({severity}): {problem['explanation']}")

    if report.get("business_impact"):
        st.write("### Business impact")
        for impact in report.get("business_impact"):
            st.markdown(f"- {impact}")

    if report.get("recommended_actions"):
        st.write("### Recommended actions")
        for action in report.get("recommended_actions"):
            st.markdown(f"- {action}")

    st.write("---")
    st.write(
        "This summary is designed for business stakeholders: it highlights the most important quality issues, explains why they matter, and shows clear next steps."
    )


def _render_validation_report(result: dict) -> None:
    if result["errors_df"].empty:
        st.success("No validation errors identified.")
        return
    st.write("### Validation report")
    st.dataframe(result["errors_df"], use_container_width=True)
    st.download_button(
        label="Download validation report",
        data=result["errors_df"].to_csv(index=False).encode("utf-8"),
        file_name="validation_report.csv",
        mime="text/csv",
    )


def _render_error_detection(result: dict, frame: pd.DataFrame) -> None:
    errors_df = result["errors_df"]
    if errors_df.empty:
        st.success("No validation issues detected. The dataset is ready for review.")
        return

    st.write("## Error detection")
    row_summary = _row_issue_summary(errors_df)
    total_rows = result["metrics"].get("row_count", 0)
    total_issues = len(errors_df)
    issue_types = errors_df["error_type"].value_counts()
    top_issue_type = issue_types.index[0] if not issue_types.empty else "N/A"

    st.markdown(
        f"**Dataset issue summary:** {len(row_summary)} rows affected, {total_issues} total issues."
    )
    st.markdown(
        f"**Most common issue:** {top_issue_type}."
    )
    st.markdown(
        "This section shows exactly where problems were found, why they matter, and how to fix them."
    )

    st.write("### Problem rows")
    st.dataframe(row_summary.sort_values(["Issue Count", "Row Number"], ascending=[False, True]).head(10), use_container_width=True)

    selected_row = st.selectbox(
        "Select a row to inspect",
        [f"Row {int(row)} — {count} issue(s)" for row, count in zip(row_summary["Row Number"], row_summary["Issue Count"])],
        format_func=lambda value: value,
    )
    selected_row_number = int(selected_row.split(" — ")[0].replace("Row ", ""))

    st.write(f"#### Row {selected_row_number} details")
    selected_errors = errors_df[errors_df["row_number"] == selected_row_number]
    st.dataframe(_format_error_table(selected_errors), use_container_width=True)

    if not frame.empty and "__original_row__" in frame.columns:
        selected_frame = frame[frame["__original_row__"] == selected_row_number].drop(columns=["__original_row__"], errors="ignore")
        if not selected_frame.empty:
            st.write("##### Row preview")
            highlight_columns = selected_errors["column_name"].tolist()
            styled_row = selected_frame.style.apply(
                lambda row: ["background-color: #fdecea" if col in highlight_columns else "" for col in row.index],
                axis=1,
            )
            st.dataframe(styled_row, use_container_width=True)

    st.write("### Error table")
    st.dataframe(_format_error_table(errors_df).head(20), use_container_width=True)
    st.download_button(
        label="Download issue register",
        data=_format_error_table(errors_df).to_csv(index=False).encode("utf-8"),
        file_name="data_quality_issues.csv",
        mime="text/csv",
    )


def _render_eda(result: dict, frame: pd.DataFrame) -> None:
    eda_summary = generate_eda_summary(frame)
    st.write("### Exploratory data analysis")
    if not eda_summary["numeric_profile"].empty:
        st.write("#### Numeric profile")
        st.dataframe(eda_summary["numeric_profile"], use_container_width=True)
    if eda_summary["categorical_profile"]:
        st.write("#### Categorical profile")
        st.dataframe(pd.DataFrame(eda_summary["categorical_profile"]), use_container_width=True)


def _render_correlation(result: dict, frame: pd.DataFrame) -> None:
    correlation_summary = calculate_correlation_summary(frame)
    if correlation_summary["correlation_matrix"].empty:
        st.warning("Not enough numeric fields available for correlation analysis.")
        return
    st.write("### Correlation analysis")
    corr_fig = plot_correlation_heatmap(correlation_summary["correlation_matrix"])
    if corr_fig is not None:
        st.plotly_chart(corr_fig, use_container_width=True)
    if correlation_summary["strong_correlations"]:
        st.write("#### Strong correlations")
        st.table(pd.DataFrame(correlation_summary["strong_correlations"]))


def _render_visual_insights(result: dict, frame: pd.DataFrame, eda_summary: dict, correlation_summary: dict) -> None:
    st.write("## Visual insights")
    st.write("A small set of charts highlights the most important data health signals for business review.")

    missing_fig = plot_missing_heatmap(frame)
    if missing_fig is not None:
        st.write("### Missing values overview")
        st.plotly_chart(missing_fig, use_container_width=True)
        st.caption(
            "The missing value view shows which fields need attention before reliable reporting can occur."
        )

    duplicate_count = result["metrics"].get("duplicate_count", 0)
    total_rows = result["metrics"].get("row_count", 0)
    if duplicate_count > 0:
        dup_fig = plot_duplicate_analysis(duplicate_count, total_rows)
        if dup_fig is not None:
            st.write("### Duplicate record analysis")
            st.plotly_chart(dup_fig, use_container_width=True)
            st.caption(
                "Duplicate rows increase the risk of overstated volume and inaccurate forecasting. Remove duplicates before reporting."
            )

    numeric_columns = [
        col
        for col in frame.columns
        if pd.to_numeric(frame[col].astype(str).replace("", pd.NA), errors="coerce").notna().sum() > 0
    ]
    top_numeric = None
    highest_spread = 0.0
    for column in numeric_columns:
        values = pd.to_numeric(frame[column], errors="coerce").dropna()
        if values.empty:
            continue
        spread = values.std()
        if spread > highest_spread:
            highest_spread = spread
            top_numeric = column

    if top_numeric:
        hist = plot_histogram(frame, top_numeric)
        if hist is not None:
            st.write(f"### Distribution highlight: {top_numeric}")
            st.plotly_chart(hist, use_container_width=True)
            caption = insights_service.generate_chart_caption(frame, top_numeric, "histogram")
            if caption:
                st.caption(caption)
    if not correlation_summary.get("correlation_matrix").empty:
        corr_fig = plot_correlation_heatmap(correlation_summary["correlation_matrix"], title="Strong Column Relationships")
        if corr_fig is not None:
            st.write("### Strong column relationships")
            st.plotly_chart(corr_fig, use_container_width=True)
            st.caption(
                "This relationship map reveals which fields move together, helping identify where changes in one area may impact another."
            )
    else:
        categorical_columns = [col for col in frame.columns if frame[col].astype(str).nunique(dropna=True) <= 10]
        if categorical_columns:
            top_category = categorical_columns[0]
            dist_fig = plot_value_distribution(frame, top_category)
            if dist_fig is not None:
                st.write(f"### Category focus: {top_category}")
                st.plotly_chart(dist_fig, use_container_width=True)
                st.caption(
                    f"This chart shows the main values in {top_category}, helping managers understand the most common categories at a glance."
                )


def _render_advanced_details(result: dict, frame: pd.DataFrame, eda_summary: dict, correlation_summary: dict) -> None:
    with st.expander("Advanced technical details", expanded=False):
        st.write("#### What was analyzed")
        st.write(
            "This section contains technical summaries of the validation, schema, and statistical profile for data teams.")

        st.write("##### Validation issues")
        if result["errors_df"].empty:
            st.write("No validation errors were found.")
        else:
            st.dataframe(result["errors_df"].head(10), use_container_width=True)
            st.write("Only the first 10 issues are shown here; full report may be downloaded above.")

        st.write("##### Dataset profile")
        if not eda_summary["numeric_profile"].empty:
            st.write("Numeric column profile")
            st.dataframe(eda_summary["numeric_profile"].head(10), use_container_width=True)
        if eda_summary["categorical_profile"]:
            st.write("Categorical profile")
            st.dataframe(pd.DataFrame(eda_summary["categorical_profile"]).head(10), use_container_width=True)

        st.write("##### Schema distribution")
        schema_df = pd.DataFrame(
            list(result["schema"].get("type_distribution", {}).items()), columns=["Type", "Count"]
        )
        if not schema_df.empty:
            schema_fig = plot_value_distribution(schema_df, "Type")
            if schema_fig is not None:
                st.plotly_chart(schema_fig, use_container_width=True)

        if correlation_summary.get("correlation_matrix") is not None and not correlation_summary["correlation_matrix"].empty:
            st.write("##### Correlation matrix")
            st.dataframe(correlation_summary["correlation_matrix"].round(2), use_container_width=True)

        st.write("##### Data preview")
        preview = frame.head(10)
        st.dataframe(preview, use_container_width=True)

        st.write("Technical details are hidden by default to preserve a clean executive view.")


def _render_data_preview(frame: pd.DataFrame, error_rows: List[int]) -> None:
    if frame.empty:
        return
    st.write("### Data preview")
    query = st.text_input("Search preview", value="", help="Filter preview values across all columns.")
    preview_frame = frame.copy()
    if query:
        mask = preview_frame.astype(str).apply(lambda row: row.str.contains(query, case=False, na=False)).any(axis=1)
        preview_frame = preview_frame[mask]
    page = st.number_input("Page", min_value=1, max_value=max(1, (len(preview_frame) - 1) // 50 + 1), value=1)
    page_frame, total_pages = paginate_dataframe(preview_frame, page, 50)
    st.write(f"Showing page {page} of {total_pages}")
    st.dataframe(page_frame, use_container_width=True)
    if error_rows:
        st.write("#### Problem row indices")
        st.write(error_rows[:20])


def _save_history(result: dict) -> None:
    signature = f"{result['file_info'].get('filename')}|{result['file_info'].get('timestamp')}|{result['status']}"
    if signature in st.session_state["saved_signatures"]:
        return
    record = {
        "filename": result["file_info"]["filename"],
        "source": result["file_info"]["source"],
        "status": result["status"],
        "total_rows": result["metrics"].get("row_count", 0),
        "total_columns": result["metrics"].get("column_count", 0),
        "quality_score": result["metrics"].get("quality_score", 0.0),
        "missing_count": result["metrics"].get("missing_count", 0),
        "duplicate_count": result["metrics"].get("duplicate_count", 0),
        "error_count": result["metrics"].get("error_count", 0),
        "processing_duration": result["metrics"].get("processing_seconds", 0.0),
        "file_size": result["file_info"].get("file_size", 0),
    }
    save_upload_history(record)
    st.session_state["saved_signatures"].add(signature)


def _render_upload_history() -> None:
    history = get_upload_history()
    if not history:
        st.warning("Upload history is not available.")
        return
    rows = [
        {
            "Filename": item.filename,
            "Source": item.source,
            "Status": item.status,
            "Rows": item.total_rows,
            "Columns": item.total_columns,
            "Score": item.quality_score,
            "Errors": item.error_count,
            "Duplicates": item.duplicate_count,
            "Duration": item.processing_duration,
            "Uploaded": item.created_at.strftime("%Y-%m-%d %H:%M:%S UTC"),
        }
        for item in history
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True)


def _render_dashboard() -> None:
    history = get_upload_history()
    if not history:
        st.warning("No historical data available.")
        return
    summary = pd.DataFrame(
        [
            {
                "Score": item.quality_score,
                "Rows": item.total_rows,
                "Errors": item.error_count,
                "Status": item.status,
            }
            for item in history[:20]
        ]
    )
    st.write("### Recent uploads")
    st.dataframe(summary, use_container_width=True)
    if not summary.empty:
        fig = px.bar(summary, x=summary.index, y="Score", title="Quality score across recent uploads")
        st.plotly_chart(fig, use_container_width=True)


def main() -> None:
    _load_custom_style()
    with st.sidebar:
        st.title("Enterprise Analytics")
        navigation = st.radio("Navigation", ["Upload", "Dashboard", "History", "About"], index=0)
        st.markdown("---")
        theme = st.selectbox("Theme mode", ["Corporate Light", "Corporate Dark"])
        if theme == "Corporate Dark":
            st.markdown("<style>body { background: #0f172a; color: #e2e8f0; }</style>", unsafe_allow_html=True)
        st.markdown("**Supported upload channels:**")
        st.markdown("- Local CSV uploads\n- External CSV URLs\n- Multiple file support\n- Large dataset handling")

    _render_header()

    if navigation == "Upload":
        source_mode = st.radio("Upload source", ["Local file", "External URL"], index=0)
        loaded_results: List[dict] = []

        if source_mode == "Local file":
            uploaded_files = st.file_uploader("Drag and drop CSV files", type=["csv"], accept_multiple_files=True)
            if uploaded_files:
                progress = st.progress(0)
                total_files = len(uploaded_files)
                for index, uploaded_file in enumerate(uploaded_files, start=1):
                    with st.spinner(f"Processing {uploaded_file.name}..."):
                        result = validate_csv_source(uploaded_file=uploaded_file, file_name=uploaded_file.name)
                    loaded_results.append(result)
                    _save_history(result)
                    progress.progress(floor(index / total_files * 100))
        else:
            external_url = st.text_input("External CSV URL")
            if st.button("Load external CSV") and external_url:
                with st.spinner("Loading external dataset..."):
                    result = validate_csv_source(external_url=external_url)
                    loaded_results.append(result)
                    _save_history(result)

        for result in loaded_results:
            st.markdown("---")
            if result["status"] == "valid":
                st.success("Validation completed successfully.")
            elif result["status"] == "invalid":
                st.warning("Validation completed with issues. Review findings below.")
            else:
                st.error("Dataset could not be validated.")

            frame = pd.concat([result["valid_df"], result["invalid_df"]], ignore_index=True)
            eda_summary = generate_eda_summary(frame)
            correlation_summary = calculate_correlation_summary(frame)
            _render_file_summary(result["file_info"])
            _render_kpi_cards(result["metrics"], eda_summary)
            _render_insights(result, frame, eda_summary, correlation_summary)
            _render_visual_insights(result, frame, eda_summary, correlation_summary)
            _render_error_detection(result, frame)
            _render_advanced_details(result, frame, eda_summary, correlation_summary)
            _render_data_preview(frame, result["errors_df"]["row_number"].dropna().astype(int).tolist() if not result["errors_df"].empty else [])

    elif navigation == "Dashboard":
        _render_dashboard()

    elif navigation == "History":
        _render_upload_history()

    else:
        st.markdown("## About this platform")
        st.markdown(
            "An enterprise data quality and analytics portal that adapts dynamically to any CSV dataset and provides validation, exploration, and reporting capabilities."
        )
        st.markdown("**Capabilities:**")
        st.markdown(
            "- Universal CSV validation\n- Dynamic dataset profiling\n- EDA and correlation analysis\n- Intelligent insights\n- Upload history and reporting"
        )


if __name__ == "__main__":
    main()
