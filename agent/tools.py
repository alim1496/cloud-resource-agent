"""
Tool functions available to the LLM agent.
Each function queries the SQLite metrics database and returns a plain string result.
"""

import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'data', 'metrics.db')


def _conn():
    return sqlite3.connect(DB_PATH)


def list_services() -> str:
    """List all services with their type, region, and status."""
    with _conn() as conn:
        rows = conn.execute("SELECT id, type, region, status FROM services").fetchall()
    lines = [f"- {r[0]} | type: {r[1]} | region: {r[2]} | status: {r[3]}" for r in rows]
    return "Running services:\n" + "\n".join(lines)


def get_cpu_usage(service_id: str, hours: int = 24) -> str:
    """Get average, min, and max CPU usage for a service over the last N hours."""
    with _conn() as conn:
        row = conn.execute("""
            SELECT ROUND(AVG(cpu_percent), 1),
                   ROUND(MIN(cpu_percent), 1),
                   ROUND(MAX(cpu_percent), 1)
            FROM cpu_metrics
            WHERE service_id = ?
              AND timestamp >= datetime('now', ? || ' hours')
        """, (service_id, f'-{hours}')).fetchone()

    if not row or row[0] is None:
        return f"No CPU data found for '{service_id}'."
    return (
        f"CPU usage for '{service_id}' over the last {hours}h:\n"
        f"  Average: {row[0]}%\n"
        f"  Min:     {row[1]}%\n"
        f"  Max:     {row[2]}%"
    )


def get_memory_usage(service_id: str, hours: int = 24) -> str:
    """Get average, min, and max memory usage for a service over the last N hours."""
    with _conn() as conn:
        row = conn.execute("""
            SELECT ROUND(AVG(memory_percent), 1),
                   ROUND(MIN(memory_percent), 1),
                   ROUND(MAX(memory_percent), 1)
            FROM memory_metrics
            WHERE service_id = ?
              AND timestamp >= datetime('now', ? || ' hours')
        """, (service_id, f'-{hours}')).fetchone()

    if not row or row[0] is None:
        return f"No memory data found for '{service_id}'."
    return (
        f"Memory usage for '{service_id}' over the last {hours}h:\n"
        f"  Average: {row[0]}%\n"
        f"  Min:     {row[1]}%\n"
        f"  Max:     {row[2]}%"
    )


def get_error_logs(service_id: str, limit: int = 10) -> str:
    """Get the most recent error logs for a service. Use service_id='all' to get error counts per service."""
    with _conn() as conn:
        if service_id.lower() == "all":
            rows = conn.execute("""
                SELECT service_id, COUNT(*) as error_count
                FROM error_logs
                GROUP BY service_id
                ORDER BY error_count DESC
            """).fetchall()
            if not rows:
                return "No error logs found."
            lines = [f"  {r[0]}: {r[1]} errors" for r in rows]
            return "Error counts per service:\n" + "\n".join(lines)

        rows = conn.execute("""
            SELECT timestamp, level, message
            FROM error_logs
            WHERE service_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
        """, (service_id, limit)).fetchall()

    if not rows:
        return f"No error logs found for '{service_id}'."
    lines = [f"[{r[0]}] {r[1]}: {r[2]}" for r in rows]
    return f"Last {len(rows)} log entries for '{service_id}':\n" + "\n".join(lines)


def get_cost_summary(days: int = 30) -> str:
    """Get total cost per service over the last N days, sorted by cost descending."""
    with _conn() as conn:
        rows = conn.execute("""
            SELECT service_id, ROUND(SUM(cost_usd), 2) as total
            FROM cost_metrics
            WHERE date >= date('now', ? || ' days')
            GROUP BY service_id
            ORDER BY total DESC
        """, (f'-{days}',)).fetchall()

    if not rows:
        return "No cost data available."
    lines = [f"  {r[0]}: ${r[1]}" for r in rows]
    total = sum(r[1] for r in rows)
    return (
        f"Cost summary (last {days} days):\n"
        + "\n".join(lines)
        + f"\n  ─────────────\n  Total: ${round(total, 2)}"
    )
