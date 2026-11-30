"""Streamlit entry point: ``streamlit run app.py``."""
from __future__ import annotations

import streamlit as st

from config.container import Container, build_container
from presentation.streamlit.components.sidebar import render_status
from presentation.streamlit.pages import about, ai_assistant, dashboard, report_library
from presentation.streamlit.styles.theme import CSS

st.set_page_config(page_title="IT Insight AI", page_icon="📊", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)


@st.cache_resource(show_spinner="Loading models and indexes…")
def get_container() -> Container:
    return build_container()


container = get_container()
render_status(container.embedder_name, container.llm_name, container.llm_available, container.status_messages)


def dashboard_page() -> None:
    dashboard.render(container)


def assistant_page() -> None:
    ai_assistant.render(container)


def library_page() -> None:
    report_library.render(container)


def about_page() -> None:
    about.render(container)


st.navigation([
    st.Page(dashboard_page, title="Dashboard", icon="📊", default=True),
    st.Page(assistant_page, title="AI Assistant", icon="💬"),
    st.Page(library_page, title="Report Library", icon="📚"),
    st.Page(about_page, title="About", icon="ℹ️"),
]).run()
