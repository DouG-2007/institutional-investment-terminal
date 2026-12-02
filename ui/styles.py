"""Institutional Terminal CSS design system for native Streamlit widgets and HTML components."""

from __future__ import annotations

import streamlit as st


def inject_clean_css() -> None:
    """Injects unified dark institutional CSS over .streamlit/config.toml theme."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;600;700&display=swap');

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
            -webkit-font-smoothing: antialiased;
        }
        .block-container {
            padding-top: 1.05rem !important;
            padding-bottom: 2.4rem !important;
            max-width: 97% !important;
        }

        /* Hide Streamlit auto-injected header anchor chain icons */
        [data-testid="stHeaderActionElements"],
        h1 a[href^="#"], h2 a[href^="#"], h3 a[href^="#"],
        h4 a[href^="#"], h5 a[href^="#"], h6 a[href^="#"] {
            display: none !important;
        }

        /* Remove text-editing caret (|) and I-beam cursor from all clickable UI controls */
        button,
        button *,
        [role="button"],
        [role="button"] *,
        [role="listbox"],
        [role="listbox"] *,
        [role="option"],
        [role="option"] *,
        [data-baseweb="tab"],
        [data-baseweb="tab"] *,
        [data-baseweb="select"],
        [data-baseweb="select"] *,
        [data-baseweb="select"] input,
        [data-testid="stExpander"] summary,
        [data-testid="stExpander"] summary *,
        [data-testid="stRadio"] label,
        [data-testid="stRadio"] label *,
        [data-testid="stCheckbox"] label,
        [data-testid="stCheckbox"] label *,
        [data-testid="stSlider"],
        [data-testid="stSlider"] *,
        [data-testid="stDownloadButton"] button,
        .inst-banner,
        .section-header,
        .kpi-card,
        .alloc-bar-card {
            caret-color: transparent !important;
            user-select: none !important;
        }
        button,
        button *,
        [role="button"],
        [role="button"] *,
        [role="option"],
        [role="option"] *,
        [data-baseweb="tab"],
        [data-baseweb="tab"] *,
        [data-baseweb="select"],
        [data-baseweb="select"] *,
        [data-baseweb="select"] input,
        [data-testid="stExpander"] summary,
        [data-testid="stExpander"] summary *,
        [data-testid="stRadio"] label,
        [data-testid="stRadio"] label *,
        [data-testid="stCheckbox"] label,
        [data-testid="stCheckbox"] label *,
        [data-testid="stDownloadButton"] button {
            cursor: pointer !important;
        }
        /* Keep real text inputs, number inputs & chat input editable with crisp caret */
        [data-baseweb="input"] input,
        [data-baseweb="textarea"] textarea,
        [data-testid="stChatInput"] textarea {
            caret-color: #60A5FA !important;
            cursor: text !important;
            user-select: text !important;
        }

        /* Scrollbars */
        ::-webkit-scrollbar { width: 8px; height: 8px; }
        ::-webkit-scrollbar-track { background: #060B16; }
        ::-webkit-scrollbar-thumb { background: #1E293B; border-radius: 6px; }
        ::-webkit-scrollbar-thumb:hover { background: #334155; }

        /* Sidebar Cohesion */
        [data-testid="stSidebar"] {
            background: linear-gradient(180deg, #080E1C 0%, #0B1221 100%) !important;
            border-right: 1px solid #1E293B !important;
        }
        [data-testid="stSidebar"] h3 {
            color: #F8FAFC !important;
            font-size: 0.98rem !important;
            font-weight: 700 !important;
            letter-spacing: -0.01em;
        }

        /* Native Inputs, Selects & Buttons */
        [data-baseweb="input"] > div,
        [data-baseweb="select"] > div,
        [data-baseweb="textarea"] > div {
            background-color: #0B1120 !important;
            border-color: #263449 !important;
            border-radius: 8px !important;
            color: #F8FAFC !important;
            transition: border-color 0.16s ease, box-shadow 0.16s ease;
        }
        [data-baseweb="input"] > div:focus-within,
        [data-baseweb="select"] > div:focus-within,
        [data-baseweb="textarea"] > div:focus-within {
            border-color: #3B82F6 !important;
            box-shadow: 0 0 0 1px rgba(59, 130, 246, 0.35) !important;
        }
        button[kind="primary"] {
            background: linear-gradient(135deg, #2563EB 0%, #1D4ED8 100%) !important;
            border: 1px solid rgba(96, 165, 250, 0.45) !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
            letter-spacing: 0.01em;
            box-shadow: 0 2px 10px rgba(37, 99, 235, 0.25) !important;
        }
        button[kind="primary"]:hover {
            background: linear-gradient(135deg, #3B82F6 0%, #2563EB 100%) !important;
            border-color: #93C5FD !important;
        }
        button[kind="secondary"] {
            background-color: #0F172A !important;
            border: 1px solid #334155 !important;
            border-radius: 8px !important;
            color: #E2E8F0 !important;
            font-weight: 500 !important;
        }
        button[kind="secondary"]:hover {
            border-color: #3B82F6 !important;
            background-color: #162238 !important;
        }

        /* Native Metrics & Chat */
        [data-testid="stMetric"] {
            background: #0B1120;
            border: 1px solid #1E293B;
            border-radius: 8px;
            padding: 0.65rem 0.85rem;
            font-variant-numeric: tabular-nums;
        }
        [data-testid="stChatMessage"] {
            background: rgba(15, 23, 42, 0.72) !important;
            border: 1px solid #1E293B !important;
            border-radius: 10px !important;
            padding: 0.75rem 1rem !important;
        }

        /* Top Institutional Banner */
        .inst-banner {
            background: linear-gradient(135deg, #09101E 0%, #162235 60%, #0D1627 100%);
            border: 1px solid #263449;
            border-left: 5px solid #3B82F6;
            border-radius: 10px;
            padding: 0.95rem 1.35rem;
            margin-bottom: 0.95rem;
            box-shadow: 0 6px 20px rgba(0, 0, 0, 0.28);
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            gap: 0.5rem;
        }
        .inst-banner h1 {
            color: #F8FAFC !important;
            font-size: 1.3rem !important;
            font-weight: 800 !important;
            margin: 0 !important;
            letter-spacing: -0.02em;
        }
        .inst-banner-meta {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.75rem;
            color: #93C5FD;
            background: rgba(30, 58, 138, 0.25);
            border: 1px solid rgba(59, 130, 246, 0.35);
            padding: 0.25rem 0.65rem;
            border-radius: 999px;
        }

        /* Section Header */
        .section-header {
            background: linear-gradient(90deg, #0D1526 0%, #172236 100%);
            border-left: 4px solid #10B981;
            border-top: 1px solid #263449;
            border-right: 1px solid #263449;
            border-bottom: 1px solid #263449;
            padding: 0.65rem 1.0rem;
            border-radius: 8px;
            margin-top: 0.95rem;
            margin-bottom: 0.75rem;
        }
        .section-header h3 {
            color: #F1F5F9 !important;
            font-size: 0.96rem !important;
            font-weight: 700 !important;
            margin: 0 !important;
        }
        .section-header span {
            color: #94A3B8 !important;
            font-size: 0.78rem !important;
            display: block;
            margin-top: 0.14rem;
        }

        /* KPI Cards */
        .kpi-card {
            background: linear-gradient(180deg, #0F172A 0%, #0B1120 100%);
            border: 1px solid #1E293B;
            border-top: 3px solid #3B82F6;
            border-radius: 9px;
            padding: 0.85rem 1.0rem;
            height: 100%;
            box-shadow: 0 3px 12px rgba(0, 0, 0, 0.18);
        }
        .kpi-card.emerald { border-top-color: #10B981; }
        .kpi-card.amber { border-top-color: #F59E0B; }
        .kpi-card.purple { border-top-color: #8B5CF6; }
        .kpi-title {
            color: #94A3B8;
            font-size: 0.71rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 0.28rem;
        }
        .kpi-value {
            color: #F8FAFC;
            font-family: 'JetBrains Mono', monospace;
            font-variant-numeric: tabular-nums;
            font-size: 1.12rem;
            font-weight: 800;
            line-height: 1.25;
            margin-bottom: 0.24rem;
        }
        .kpi-sub {
            color: #CBD5E1;
            font-size: 0.75rem;
            line-height: 1.38;
        }

        /* Callout Box */
        .insight-callout {
            background: rgba(15, 23, 42, 0.86);
            border: 1px solid #263449;
            border-left: 4px solid #3B82F6;
            border-radius: 8px;
            padding: 0.78rem 1.05rem;
            margin: 0.55rem 0 0.85rem 0;
            color: #E2E8F0;
            font-size: 0.84rem;
            line-height: 1.52;
        }

        /* Allocation Segmented Progress Bar */
        .alloc-bar-card {
            background: #0B1120;
            border: 1px solid #1E293B;
            border-radius: 9px;
            padding: 0.7rem 0.95rem;
            margin: 0.45rem 0 0.85rem 0;
        }
        .alloc-bar-header {
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 0.5rem;
            font-size: 0.78rem;
            color: #CBD5E1;
            margin-bottom: 0.45rem;
        }
        .alloc-bar-track {
            width: 100%;
            height: 10px;
            background: #1E293B;
            border-radius: 999px;
            overflow: hidden;
            display: flex;
        }
        .alloc-seg-hard { background: linear-gradient(90deg, #2563EB, #3B82F6); height: 100%; }
        .alloc-seg-crypto { background: linear-gradient(90deg, #7C3AED, #A855F7); height: 100%; }

        /* Deep Dive Diagnostic HTML Panels */
        .dd-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 0.75rem;
            margin: 0.5rem 0 0.85rem 0;
        }
        .dd-panel {
            background: #0B1120;
            border: 1px solid #1E293B;
            border-radius: 9px;
            padding: 0.8rem 0.95rem;
        }
        .dd-panel-title {
            font-size: 0.74rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #93C5FD;
            margin-bottom: 0.5rem;
            border-bottom: 1px solid #1E293B;
            padding-bottom: 0.35rem;
        }
        .dd-kv-row {
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            gap: 0.75rem;
            padding: 0.24rem 0;
            border-bottom: 1px dashed rgba(30, 41, 59, 0.75);
            font-size: 0.8rem;
        }
        .dd-kv-row:last-child { border-bottom: none; }
        .dd-kv-label { color: #94A3B8; }
        .dd-kv-val {
            color: #F8FAFC;
            font-family: 'JetBrains Mono', monospace;
            font-variant-numeric: tabular-nums;
            font-weight: 600;
            text-align: right;
        }

        /* Wide Legible HTML Tables */
        .inst-table-wrap {
            width: 100%;
            overflow-x: auto;
            border-radius: 8px;
            border: 1px solid #1E293B;
            margin-bottom: 0.9rem;
            background: #0B1120;
        }
        table.inst-html-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 0.82rem;
            color: #E2E8F0;
            table-layout: auto;
            font-variant-numeric: tabular-nums;
        }
        table.inst-html-table thead tr {
            background: #172236;
            border-bottom: 2px solid #263449;
        }
        table.inst-html-table th {
            padding: 0.6rem 0.8rem;
            text-align: left;
            font-weight: 700;
            color: #93C5FD;
            font-size: 0.74rem;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            word-break: normal !important;
            overflow-wrap: break-word !important;
            hyphens: none !important;
            vertical-align: bottom;
        }
        table.inst-html-table td {
            padding: 0.56rem 0.8rem;
            border-bottom: 1px solid #1E293B;
            vertical-align: top;
            line-height: 1.45;
            word-break: normal !important;
            overflow-wrap: break-word !important;
            hyphens: none !important;
        }
        table.inst-html-table tbody tr:hover {
            background: rgba(30, 41, 59, 0.45);
        }
        table.inst-html-table tbody tr:nth-child(even) {
            background: rgba(15, 23, 42, 0.55);
        }

        /* Status Badges */
        .st-badge {
            display: inline-block;
            padding: 0.14rem 0.52rem;
            border-radius: 5px;
            font-size: 0.72rem;
            font-weight: 700;
            font-family: 'JetBrains Mono', monospace;
            white-space: nowrap;
        }
        .st-badge.green { background: rgba(16, 185, 129, 0.18); color: #34D399; border: 1px solid rgba(16, 185, 129, 0.4); }
        .st-badge.amber { background: rgba(245, 158, 11, 0.18); color: #FBBF24; border: 1px solid rgba(245, 158, 11, 0.4); }
        .st-badge.red   { background: rgba(239, 68, 68, 0.18); color: #F87171; border: 1px solid rgba(239, 68, 68, 0.4); }
        .st-badge.blue  { background: rgba(59, 130, 246, 0.18); color: #60A5FA; border: 1px solid rgba(59, 130, 246, 0.4); }

        /* Native Tab Bar & Expander Cohesion */
        .stTabs [data-baseweb="tab-list"] {
            gap: 0.4rem;
            background: #0B1120;
            border: 1px solid #1E293B;
            border-radius: 10px;
            padding: 0.35rem;
        }
        .stTabs [data-baseweb="tab"] {
            border-radius: 7px;
            padding: 0.5rem 0.9rem;
            font-weight: 600;
            font-size: 0.86rem;
            color: #94A3B8;
        }
        .stTabs [aria-selected="true"] {
            background: #1E293B !important;
            color: #F8FAFC !important;
            border-bottom: 2px solid #3B82F6 !important;
        }
        [data-testid="stExpander"] {
            background: rgba(15, 23, 42, 0.55);
            border: 1px solid #1E293B;
            border-radius: 8px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
