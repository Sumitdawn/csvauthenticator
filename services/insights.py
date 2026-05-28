from typing import Dict, List

import numpy as np
import pandas as pd


def _safe_mean(series: pd.Series):
    try:
        return float(series.mean())
    except Exception:
        return None


def generate_insights(eda_summary: Dict[str, object], result: Dict[str, object], correlation_summary: Dict[str, object]) -> Dict[str, object]:
    """Create executive summary, key findings, business impact, and recommendations."""
    frame = result.get("valid_df") if not result.get("valid_df", pd.DataFrame()).empty else result.get("invalid_df", pd.DataFrame())
    metrics = result.get("metrics", {})
    numeric_profile = eda_summary.get("numeric_profile")
    categorical_profile = eda_summary.get("categorical_profile", [])

    top_problems = []
    business_impact = []
    recommended_actions = []
    condition_parts = []

    health_score = metrics.get("quality_score", 0)
    missing_count = metrics.get("missing_count", 0)
    duplicate_count = metrics.get("duplicate_count", 0)
    error_count = metrics.get("error_count", 0)

    if health_score >= 85 and missing_count == 0 and duplicate_count == 0 and error_count == 0:
        overall_status = "Healthy"
        condition_parts.append("The dataset is in good shape for reporting and analysis.")
    elif health_score >= 70:
        overall_status = "Caution"
        condition_parts.append("The dataset has some issues that should be addressed before critical decisions.")
    else:
        overall_status = "Needs attention"
        condition_parts.append("The dataset has quality gaps that may reduce confidence in results.")

    if missing_count > 0:
        top_problems.append(
            {
                "title": "Missing values",
                "severity": "High" if missing_count > 0 else "Medium",
                "explanation": f"{missing_count} missing values were found across key columns.",
            }
        )
        business_impact.append(
            "Missing data can weaken trend analysis and lead to incomplete business conclusions."
        )
        recommended_actions.append(
            "Review data collection and fill missing values where appropriate or exclude incomplete records from key reports."
        )

    if duplicate_count > 0:
        top_problems.append(
            {
                "title": "Duplicate records",
                "severity": "High" if duplicate_count > 0 else "Medium",
                "explanation": f"{duplicate_count} duplicate rows were detected.",
            }
        )
        business_impact.append(
            "Duplicate rows can inflate counts, distort trends, and lead to wrong resource decisions."
        )
        recommended_actions.append(
            "Remove duplicate records using unique business identifiers before final reporting."
        )

    if error_count > 0 and error_count != missing_count:
        top_problems.append(
            {
                "title": "Validation issues",
                "severity": "Medium",
                "explanation": f"{error_count} validation issues were identified in the dataset.",
            }
        )
        business_impact.append(
            "Validation issues reduce confidence in the data and may indicate process gaps."
        )
        recommended_actions.append(
            "Review the validation report, fix the source data, and reprocess the dataset."
        )

    if isinstance(numeric_profile, pd.DataFrame) and not numeric_profile.empty:
        for _, row in numeric_profile.head(3).iterrows():
            column = row["column"]
            std = row.get("std")
            mean = row.get("mean")
            if pd.notna(std) and pd.notna(mean) and float(std) > 3 * max(1.0, abs(float(mean))):
                top_problems.append(
                    {
                        "title": f"High variability in {column}",
                        "severity": "Medium",
                        "explanation": f"{column} shows high dispersion, which may indicate inconsistent values or mixed units.",
                    }
                )
                recommended_actions.append(
                    f"Inspect {column} for inconsistent formatting or unit errors before using it in reports."
                )
                break

    if not top_problems:
        top_problems.append(
            {
                "title": "No significant issues identified",
                "severity": "Low",
                "explanation": "The dataset appears generally stable and ready for further review.",
            }
        )
        business_impact.append(
            "The data is suitable for executive reporting with only routine review recommended."
        )

    condition_summary = " ".join(condition_parts)
    if not condition_summary:
        condition_summary = "A quick quality review was performed and key indicators are available."

    executive_summary = f"Dataset health score is {health_score}%. {condition_summary}"

    return {
        "overall_status": overall_status,
        "condition_summary": condition_summary,
        "executive_summary": executive_summary,
        "top_problems": top_problems,
        "business_impact": business_impact,
        "recommended_actions": recommended_actions,
    }


def generate_chart_caption(frame: pd.DataFrame, column: str, chart_type: str) -> str:
    """Return a short caption and interpretation for a chart targeting `column`."""
    if column not in frame.columns:
        return ""
    col_series = frame[column]
    non_null = pd.to_numeric(col_series.astype(str).replace("", pd.NA), errors="coerce").dropna()
    if chart_type == "histogram":
        if non_null.empty:
            top = col_series.value_counts().head(3).to_dict()
            return f"Categorical distribution with top values: {top}." if top else "No data to display."
        desc = non_null.describe()
        try:
            return f"Distribution for {column}: mean {desc.get('mean'):.2f}, median {desc.get('50%'):.2f}, std {desc.get('std'):.2f}."
        except Exception:
            return f"Distribution for {column}."
    if chart_type == "box":
        if non_null.empty:
            return f"Boxplot for {column} (non-numeric or insufficient data)."
        q1 = non_null.quantile(0.25)
        q3 = non_null.quantile(0.75)
        iqr = q3 - q1
        return f"Boxplot shows spread (IQR={iqr:.2f}) and potential outliers beyond 1.5*IQR."
    if chart_type == "scatter":
        return f"Scatter plot exploring relationship involving {column}. Look for linear trends, clusters or heteroskedasticity."
    return ""
