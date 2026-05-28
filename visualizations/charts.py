import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def plot_correlation_heatmap(correlation_matrix: pd.DataFrame, title: str = "Correlation Heatmap"):
    if correlation_matrix.empty:
        return None
    fig = px.imshow(
        correlation_matrix,
        color_continuous_scale="RdBu",
        zmin=-1,
        zmax=1,
        title=title,
        labels={"x": "", "y": ""},
    )
    fig.update_layout(margin=dict(l=40, r=40, t=70, b=40), coloraxis_colorbar=dict(title="Correlation"))
    fig.update_traces(hovertemplate="%{x} vs %{y}: %{z:.2f}<extra></extra>")
    return fig


def plot_missing_heatmap(frame: pd.DataFrame, title: str = "Missing Value Heatmap"):
    if frame.empty:
        return None
    missing_matrix = frame.isna() | frame.eq("")
    fig = px.imshow(
        missing_matrix.transpose(),
        color_continuous_scale=["#ffffff", "#f97316"],
        aspect="auto",
        labels={"x": "Row", "y": "Column"},
        title=title,
    )
    fig.update_layout(margin=dict(l=40, r=40, t=70, b=40))
    fig.update_coloraxes(showscale=False)
    return fig


def plot_histogram(frame: pd.DataFrame, column: str):
    if column not in frame.columns:
        return None
    fig = px.histogram(frame, x=column, nbins=25, title=f"Distribution for {column}")
    fig.update_layout(margin=dict(l=40, r=40, t=60, b=40), xaxis_title=column, yaxis_title="Count")
    fig.update_traces(marker_color="#2563eb", opacity=0.8)
    return fig


def plot_boxplot(frame: pd.DataFrame, column: str):
    if column not in frame.columns:
        return None
    fig = px.box(frame, y=column, title=f"Boxplot for {column}")
    fig.update_layout(margin=dict(l=40, r=40, t=60, b=40), yaxis_title=column)
    fig.update_traces(marker_color="#1d4ed8")
    return fig


def plot_scatter(frame: pd.DataFrame, x_column: str, y_column: str):
    if x_column not in frame.columns or y_column not in frame.columns:
        return None
    fig = px.scatter(frame, x=x_column, y=y_column, title=f"Scatter plot {x_column} vs {y_column}")
    fig.update_layout(margin=dict(l=40, r=40, t=60, b=40), xaxis_title=x_column, yaxis_title=y_column)
    fig.update_traces(marker=dict(color="#2563eb", opacity=0.8))
    return fig


def plot_value_distribution(frame: pd.DataFrame, column: str):
    if column not in frame.columns:
        return None
    counts = frame[column].astype(str).value_counts().reset_index()
    counts.columns = [column, "count"]
    fig = px.bar(counts.head(10), x=column, y="count", title=f"Top values for {column}")
    fig.update_layout(margin=dict(l=40, r=40, t=60, b=40), xaxis_title=column, yaxis_title="Count")
    fig.update_traces(marker_color="#0f766e")
    return fig


def plot_duplicate_analysis(duplicate_count: int, total_rows: int, title: str = "Duplicate Record Analysis"):
    if total_rows <= 0:
        return None
    unique_count = max(total_rows - duplicate_count, 0)
    summary = pd.DataFrame(
        {"Status": ["Unique rows", "Duplicate rows"], "Count": [unique_count, duplicate_count]}
    )
    fig = px.bar(summary, x="Status", y="Count", color="Status", title=title, text="Count")
    fig.update_layout(margin=dict(l=40, r=40, t=60, b=40), showlegend=False)
    fig.update_traces(marker=dict(opacity=0.8), textposition="outside")
    return fig


def plot_distribution_cards(frame: pd.DataFrame, numeric_columns: list):
    if not numeric_columns:
        return None
    values = []
    for column in numeric_columns[:4]:
        avg = frame[column].mean()
        values.append({"column": column, "mean": avg})
    return pd.DataFrame(values)
