import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import streamlit as st
from agent.agent import run

st.set_page_config(page_title="Cloud Resource Agent", page_icon="☁️", layout="wide")
st.title("☁️ Cloud Resource Agent")
st.caption("Ask questions about your cloud infrastructure in plain English.")

# Sidebar — example queries
with st.sidebar:
    st.header("Example Queries")
    examples = [
        "List all running services",
        "Which service has the highest CPU usage?",
        "Show me recent errors from payment-service",
        "What is the most expensive service this month?",
        "How is the memory usage of ml-pipeline?",
        "Which service has the most errors?",
    ]
    for ex in examples:
        if st.button(ex, use_container_width=True):
            st.session_state.pending_query = ex

# Session state
if "messages" not in st.session_state:
    st.session_state.messages = []
if "history" not in st.session_state:
    st.session_state.history = []
if "pending_query" not in st.session_state:
    st.session_state.pending_query = None

# Render chat history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("tool_calls"):
            with st.expander("Tools called"):
                for tc in msg["tool_calls"]:
                    args_str = ", ".join(f"{k}={v}" for k, v in tc["args"].items()) if tc["args"] else ""
                    st.code(f"{tc['tool']}({args_str})", language="python")

# Handle input
query = st.chat_input("Ask about your infrastructure...") or st.session_state.pop("pending_query", None)

if query:
    # Show user message
    st.session_state.messages.append({"role": "user", "content": query})
    with st.chat_message("user"):
        st.markdown(query)

    # Run agent
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            answer, tool_calls = run(query, st.session_state.history)
        st.markdown(answer)
        if tool_calls:
            with st.expander("Tools called"):
                for tc in tool_calls:
                    args_str = ", ".join(f"{k}={v}" for k, v in tc["args"].items()) if tc["args"] else ""
                    st.code(f"{tc['tool']}({args_str})", language="python")

    # Update history for multi-turn conversation
    st.session_state.history.append({"role": "user", "content": query})
    st.session_state.history.append({"role": "assistant", "content": answer})
    st.session_state.messages.append({"role": "assistant", "content": answer, "tool_calls": tool_calls})
