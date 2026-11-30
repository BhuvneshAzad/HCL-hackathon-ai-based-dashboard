"""AI assistant: grounded Q&A over the selected annual reports (R2)."""
from __future__ import annotations

import streamlit as st

from presentation.streamlit.components.chat_interface import render_answer, render_history

EXAMPLES = (
    "What was TCS revenue in FY2025-26?",
    "Compare TCS revenue in FY2024-25 and FY2025-26.",
    "What was Infosys operating margin?",
    "What are HCLTech's disclosed AI initiatives?",
    "What was Google's revenue?",
    "Predict TCS's stock price next year.",
)


def render(container) -> None:
    st.title("Ask the annual reports")
    st.caption("Answers come only from the selected reports, with page-level citations. "
               "If the reports do not contain the answer you will see: "
               "“Not found in the provided annual reports.”")

    library = container.report_library
    companies = library.companies()
    names = {c.company_id: c.name for c in companies}
    years = sorted({r.financial_year for r in library.list_reports() if r.indexed}, reverse=True)

    c1, c2 = st.columns([3, 2])
    selected = c1.multiselect("Companies", list(names), default=list(names), format_func=lambda c: names[c])
    selected_years = c2.multiselect("Financial years", years, default=years)
    if not any(r.indexed for r in library.list_reports()):
        st.warning("No indexed reports yet – add them on the Report Library page.")

    history: list[dict] = st.session_state.setdefault("chat_history", [])
    with st.expander("Example questions"):
        cols = st.columns(len(EXAMPLES))
        for col, example in zip(cols, EXAMPLES):
            if col.button(example, width="stretch"):
                st.session_state["pending_question"] = example

    render_history(history)
    question = st.chat_input("Ask about revenue, margins, headcount, attrition, AI, risks…")
    question = question or st.session_state.pop("pending_question", None)
    if not question:
        if history and st.button("Clear conversation"):
            st.session_state["chat_history"] = []
            st.rerun()
        return

    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Searching the reports…"):
            answer = container.answer_question.execute(question, tuple(selected), tuple(selected_years))
        render_answer(answer)
    history.append({"question": question, "answer": answer})
