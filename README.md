# Enterprise Data Quality & Exploratory Analytics Platform

A production-grade Streamlit application for universal CSV ingestion, validation, exploratory analytics, correlation analysis, and enterprise reporting.

## Overview

This platform adapts automatically to any CSV dataset and delivers dynamic schema detection, smart validation, data quality scoring, EDA, correlation analysis, and interactive visual dashboards.

## Features

- Drag-and-drop CSV upload
- Multiple file support
- External CSV URL ingestion
- Dynamic dataset profiling and schema detection
- Smart validation for missing values, duplicates, corruption, and formatting issues
- Data quality score and completeness reporting
- Exploratory data analysis for numeric and categorical data
- Correlation and covariance analysis
- Interactive Plotly visualizations and dashboards
- Downloadable validation and quality reports
- Upload history persistence via SQLAlchemy
- Enterprise-grade logging to `logs/app.log`

## Installation

1. Ensure Python 3.9 or later is installed.
2. Create and activate a virtual environment.
3. Install dependencies:

```bash
pip install -r requirements.txt
```

## Run the application

From the project root, run:

```bash
streamlit run app.py
```

Then open the local URL shown in the terminal.

## Folder structure

```
project/
├── app.py
├── assets/
│   └── style.css
├── analytics/
│   ├── __init__.py
│   ├── correlation.py
│   └── eda.py
├── database/
│   ├── __init__.py
│   ├── db_manager.py
│   └── models.py
├── logs/
├── reports/
├── services/
│   ├── __init__.py
│   ├── quality.py
│   └── schema_detection.py
├── uploads/
├── utils/
│   ├── __init__.py
│   └── dataframe_utils.py
├── validator/
│   ├── __init__.py
│   └── engine.py
├── requirements.txt
└── README.md
```

## Capabilities

- Universal CSV validation for any schema
- Dynamic detection of numeric, categorical, date, boolean, email, and phone-like fields
- Missing value and duplicate detection
- Hidden whitespace and control character scanning
- Data quality scoring and completeness metrics
- Numeric statistics, frequency counts, and distribution analysis
- Correlation heatmaps and relationship summaries
- Interactive charts and dataset preview
- Downloadable validation and quality reports

## Logging

Logs are written to `logs/app.log` and capture upload events, validation findings, processing metrics, and exceptions.

## Database support

The platform uses SQLAlchemy and persists upload history to SQLite by default. Use the `DATABASE_URL` environment variable to connect PostgreSQL or MySQL if available.
