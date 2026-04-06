"""
LLM agent using Ollama with tool calling.
The agent receives a user query, decides which tools to call,
executes them, and returns a final answer.
"""

import ollama
import time
import logging
from agent.tools import list_services, get_cpu_usage, get_memory_usage, get_error_logs, get_cost_summary

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

MODEL = "qwen2.5"

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "list_services",
            "description": "List all running cloud services with their type, region, and status.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_cpu_usage",
            "description": "Get CPU usage statistics for a specific service over the last N hours.",
            "parameters": {
                "type": "object",
                "properties": {
                    "service_id": {"type": "string", "description": "The service identifier, e.g. 'web-api'"},
                    "hours":      {"type": "integer", "description": "Time window in hours (default 24)"},
                },
                "required": ["service_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_memory_usage",
            "description": "Get memory usage statistics for a specific service over the last N hours.",
            "parameters": {
                "type": "object",
                "properties": {
                    "service_id": {"type": "string", "description": "The service identifier"},
                    "hours":      {"type": "integer", "description": "Time window in hours (default 24)"},
                },
                "required": ["service_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_error_logs",
            "description": "Get the most recent error and warning logs for a specific service. Use service_id='all' to get error counts per service.",
            "parameters": {
                "type": "object",
                "properties": {
                    "service_id": {"type": "string", "description": "The service identifier, or 'all' for all services"},
                    "limit":      {"type": "integer", "description": "Number of log entries to return (default 10)"},
                },
                "required": ["service_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_cost_summary",
            "description": "Get total cost breakdown per service over the last N days.",
            "parameters": {
                "type": "object",
                "properties": {
                    "days": {"type": "integer", "description": "Time window in days (default 30)"},
                },
                "required": [],
            },
        },
    },
]


import re

def _clean(text: str) -> str:
    """Strip model artifact tags from the output."""
    if not text:
        return text
    text = re.sub(r"<\|im_start\|>.*?(\n|$)", "", text)
    text = re.sub(r"<tool_response>.*?</tool_response>", "", text, flags=re.DOTALL)
    return text.strip()


def _coerce(args, int_keys):
    """Coerce specified keys to int — LLMs sometimes pass integers as strings."""
    for k in int_keys:
        if k in args:
            args[k] = int(args[k])
    return args


TOOL_MAP = {
    "list_services":    lambda args: list_services(),
    "get_cpu_usage":    lambda args: get_cpu_usage(**_coerce(args, ["hours"])),
    "get_memory_usage": lambda args: get_memory_usage(**_coerce(args, ["hours"])),
    "get_error_logs":   lambda args: get_error_logs(**_coerce(args, ["limit"])),
    "get_cost_summary": lambda args: get_cost_summary(**_coerce({k: v for k, v in args.items() if k == "days"}, ["days"])),
}

SYSTEM_PROMPT = """You are a cloud infrastructure assistant. You help engineers
inspect and diagnose cloud resources by querying real-time metrics.

Rules:
- Always call the relevant tool before answering.
- Always display the full tool result verbatim in your response — never summarize or paraphrase it with placeholders.
- Never say things like "the output is shown below" without actually showing it.
- After displaying the data, add a short analysis if relevant.
- Never make up numbers."""


def run(user_query: str, history: list) -> tuple[str, list]:
    """
    Run the agent for a single user query.
    Returns (final_answer, updated_tool_calls_log).
    """
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages += history[-6:]  # Keep last 3 exchanges
    messages.append({"role": "user", "content": user_query})

    tool_calls_log = []
    seen_calls = set()

    # Phase 1 — tool calling loop (max 3 rounds)
    for iteration in range(3):
        logging.info(f"[Iteration {iteration+1}] Calling model with tools...")
        t0 = time.time()
        response = ollama.chat(model=MODEL, messages=messages, tools=TOOL_DEFINITIONS)
        logging.info(f"[Iteration {iteration+1}] Model responded in {time.time()-t0:.2f}s")

        msg = response.message

        if not msg.tool_calls:
            logging.info("[Done] Model gave final answer directly.")
            return _clean(msg.content), tool_calls_log

        messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": msg.tool_calls})

        for tc in msg.tool_calls:
            fn_name = tc.function.name
            fn_args = dict(tc.function.arguments)
            call_key = (fn_name, str(sorted(fn_args.items())))

            if call_key in seen_calls:
                logging.info(f"[Duplicate] {fn_name} skipped.")
                continue
            seen_calls.add(call_key)

            logging.info(f"[Tool] Calling {fn_name}({fn_args})")
            t0 = time.time()
            result = TOOL_MAP[fn_name](fn_args)
            logging.info(f"[Tool] {fn_name} completed in {time.time()-t0:.3f}s")

            tool_calls_log.append({"tool": fn_name, "args": fn_args})
            messages.append({"role": "tool", "content": result})

    # Phase 2 — force final answer without tools
    logging.info("[Final] Forcing answer without tools...")
    messages.append({"role": "user", "content": "Based on the data retrieved above, answer the original question."})
    t0 = time.time()
    final = ollama.chat(model=MODEL, messages=messages)
    logging.info(f"[Final] Model responded in {time.time()-t0:.2f}s")
    return _clean(final.message.content), tool_calls_log
