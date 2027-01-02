"""Tab 6: Read-Only AI Portfolio Analyst (Google Antigravity SDK Agent)."""

from __future__ import annotations

import html

import streamlit as st

from core.ai_analyst import InstitutionalAIAnalyst
from ui.components import render_section_header


def render_tab_analyst(*, capital_usd: float) -> None:
    """Renders Tab 6: Strictly read-only conversational AI analyst locked down to 8 core tools."""
    render_section_header(
        "AI Portfolio Analyst — Read-Only Google Antigravity Agent",
        "Conversational quantitative & forensic analyst wired exclusively to deterministic core/ Python tools (zero shell/file/SQLite write access)",
    )

    analyst = InstitutionalAIAnalyst()
    agent_ok, agent_status_msg = analyst.is_available()

    top_a1, top_a2 = st.columns([3, 1])
    with top_a1:
        if agent_ok:
            st.markdown(
                f'<div class="insight-callout" style="border-left-color:#10B981;">'
                f'<strong>Agent Status:</strong> <code>{html.escape(agent_status_msg)}</code><br>'
                f'• Built-in file/shell/web/subagent tools: <strong>DISABLED</strong> (<code>BuiltinTools.none()</code> + <code>policy.deny_all()</code>).<br>'
                f'• Active deterministic tools (8): <code>get_portfolio_snapshot</code>, <code>audit_single_asset</code>, '
                f'<code>get_macro_and_geopolitics</code>, <code>simulate_shannon_inflow</code>, <code>simulate_ltv_stress_test</code>, '
                f'<code>run_opportunity_screener</code>, <code>get_backtest_and_risk_metrics</code>, <code>get_framework_v4_audit</code>.'
                f'</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<div class="insight-callout" style="border-left-color:#F59E0B;">'
                f'<strong>AI Analyst Standby Mode:</strong> {html.escape(agent_status_msg)}<br>'
                f'Add <code>GEMINI_API_KEY=...</code> to your root <code>.env</code> file to activate live conversational reasoning. '
                f'All deterministic quantitative modules (Tabs 1–5 and 360° Master PDF export) remain 100% operational.'
                f'</div>',
                unsafe_allow_html=True,
            )
    with top_a2:
        model_options = {
            "Auto (Smart Fallback)": "auto",
            "gemini-3.5-flash-lite (Fast / Free-Tier)": "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite (Ultra-Fast)": "gemini-3.1-flash-lite",
            "gemini-3.8-flash (Antigravity Default)": "gemini-3.8-flash",
            "gemini-4-hydrogen": "gemini-4-hydrogen",
        }
        chosen_label = st.selectbox(
            "Agent Model",
            options=list(model_options.keys()),
            index=0,
            key="ai_agent_model_select",
        )
        selected_agent_model = model_options[chosen_label]
        devils_advocate_mode = st.toggle(
            "😈 Devil's Advocate Mode",
            value=False,
            key="ai_devils_advocate_toggle",
            help="Neutral third-person framing: surfaces 3 thesis-invalidating scenarios & balance-sheet risks before concluding.",
        )
        if st.button("🗑️ New Chat Session", width="stretch", key="btn_reset_ai_chat"):
            st.session_state["ai_chat_history"] = []
            st.session_state["ai_conversation_id"] = None
            st.session_state["ai_pending_prompt"] = None
            st.rerun()

    st.markdown("##### ⚡ Quick Institutional Prompts")
    qp1, qp2, qp3, qp4, qp5 = st.columns(5)
    with qp1:
        if st.button("📊 Audit Portfolio Look-Through & Risks", width="stretch", disabled=not agent_ok, key="qp_port"):
            st.session_state["ai_pending_prompt"] = (
                "Audit our current portfolio allocation, top ETF look-through overlap exposures, "
                "macro cycle regime, and highlight the key geopolitical/valuation risks."
            )
    with qp2:
        if st.button("💧 Simulate $15k Shannon Inflow", width="stretch", disabled=not agent_ok, key="qp_shannon"):
            st.session_state["ai_pending_prompt"] = (
                "Simulate deploying a fresh $15,000 USD cash inflow using Shannon's Demon (zero tax-drag). "
                "Show exact suggested USD allocations and current Sovereign Multiple metrics for qualified holdings."
            )
    with qp3:
        if st.button("🛡️ Stress-Test -55% Eq / -80% BTC Silos", width="stretch", disabled=not agent_ok, key="qp_ltv"):
            st.session_state["ai_pending_prompt"] = (
                "Run a separated-silo solvency stress test with a -55% equity shock and a -80% Bitcoin shock "
                "using the IBKR 0–15% baseline and BTC Aave V3 0–10% silo (LT=85%). Is Health Factor >= 4.25 in neutral regime?"
            )
    with qp4:
        if st.button("🔎 Screen Best 5-Filter Candidates", width="stretch", disabled=not agent_ok, key="qp_screen"):
            st.session_state["ai_pending_prompt"] = (
                "Run the quantitative opportunity screener for both stocks and cryptoassets, "
                "and rank candidates by forensic quality (Altman Z'', Beneish M, Piotroski F, Sloan_Op, ROIC vs WACC, Real Earnings, MVRV 4Y Z)."
            )
    with qp5:
        active_tab4_tk = st.session_state.get("deep_dive_ticker", "NVDA")
        if st.button(f"🔬 Deep-Audit {active_tab4_tk}", width="stretch", disabled=not agent_ok, key="qp_dd_active"):
            st.session_state["ai_pending_prompt"] = (
                f"Run a full forensic, valuation, M&A/protocol audit on {active_tab4_tk}, "
                f"contrasting Reverse DCF / Sovereign Multiple against framework thresholds and macro context."
            )

    for msg in st.session_state["ai_chat_history"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            meta_parts = []
            if msg.get("model"):
                meta_parts.append(f"Model: `{msg['model']}`")
            if msg.get("tools"):
                meta_parts.append("Deterministic tools consulted: " + ", ".join(f"`{t}`" for t in msg["tools"]))
            if meta_parts:
                st.caption(" | ".join(meta_parts))

    typed_chat = st.chat_input(
        "Ask the AI Portfolio Analyst (e.g., Audit NVDA forensic health, compare JPM vs NU, or stress-test LTV)...",
        disabled=not agent_ok,
    )
    active_prompt = st.session_state.pop("ai_pending_prompt", None) or typed_chat

    if active_prompt and agent_ok:
        st.session_state["ai_chat_history"].append({"role": "user", "content": active_prompt})
        with st.chat_message("user"):
            st.markdown(active_prompt)

        with st.chat_message("assistant"):
            with st.status("Consulting deterministic core/ engines via Google Antigravity SDK...", expanded=True) as ag_status:
                st.write("Executing read-only Python tools over SQLite & valuation models...")
                turn_res = analyst.ask(
                    question=active_prompt,
                    conversation_id=st.session_state.get("ai_conversation_id"),
                    capital_usd=capital_usd,
                    preferred_model=selected_agent_model,
                    devils_advocate=devils_advocate_mode,
                )
                if turn_res.error:
                    ag_status.update(label="⚠️ Agent Notice / Fallback Triggered", state="error", expanded=False)
                else:
                    tools_str = ", ".join(turn_res.tools_invoked) if turn_res.tools_invoked else "direct synthesis"
                    ag_status.write(f"Model: `{turn_res.model_used}` | Tools: `{tools_str}`")
                    ag_status.update(label=f"✅ Completed via `{turn_res.model_used}` ({len(turn_res.tools_invoked)} tool calls)", state="complete", expanded=False)
            if turn_res.error:
                err_text = f"⚠️ **AI Analyst Notice:** {turn_res.error}"
                st.warning(err_text)
                st.session_state["ai_chat_history"].append({"role": "assistant", "content": err_text, "tools": turn_res.tools_invoked})
            else:
                if turn_res.conversation_id:
                    st.session_state["ai_conversation_id"] = turn_res.conversation_id
                st.markdown(turn_res.answer_text)
                meta_parts = []
                if turn_res.model_used:
                    meta_parts.append(f"Model: `{turn_res.model_used}`")
                if turn_res.tools_invoked:
                    meta_parts.append("Deterministic tools consulted: " + ", ".join(f"`{t}`" for t in turn_res.tools_invoked))
                if meta_parts:
                    st.caption(" | ".join(meta_parts))
                st.session_state["ai_chat_history"].append(
                    {
                        "role": "assistant",
                        "content": turn_res.answer_text,
                        "tools": turn_res.tools_invoked,
                        "model": turn_res.model_used,
                    }
                )
