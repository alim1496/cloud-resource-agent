"""
Generates synthetic cloud metrics for 7 services over the last 30 days
and stores them in a SQLite database (data/metrics.db).
"""

import sqlite3
import random
import os
from datetime import datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(__file__), 'metrics.db')

SERVICES = [
    {'id': 'web-api',          'type': 'EC2',    'region': 'us-east-1'},
    {'id': 'payment-service',  'type': 'EC2',    'region': 'us-east-1'},
    {'id': 'auth-service',     'type': 'Lambda', 'region': 'us-west-2'},
    {'id': 'database',         'type': 'RDS',    'region': 'us-east-1'},
    {'id': 'cache',            'type': 'ElastiCache', 'region': 'us-east-1'},
    {'id': 'ml-pipeline',      'type': 'EC2',    'region': 'eu-west-1'},
    {'id': 'notification-svc', 'type': 'Lambda', 'region': 'us-west-2'},
]

ERROR_TEMPLATES = [
    "ConnectionTimeout: upstream service unreachable",
    "NullPointerException in request handler",
    "DatabaseConnectionPool exhausted",
    "Rate limit exceeded for downstream API",
    "Memory allocation failed",
    "SSL certificate verification failed",
    "Request payload too large",
    "Unauthorized: invalid token",
]

COST_PER_DAY = {
    'web-api':          lambda: round(random.uniform(8, 14), 2),
    'payment-service':  lambda: round(random.uniform(6, 10), 2),
    'auth-service':     lambda: round(random.uniform(1, 3), 2),
    'database':         lambda: round(random.uniform(15, 22), 2),
    'cache':            lambda: round(random.uniform(3, 6), 2),
    'ml-pipeline':      lambda: round(random.uniform(20, 35), 2),
    'notification-svc': lambda: round(random.uniform(1, 2), 2),
}


def create_tables(conn):
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS services (
            id TEXT PRIMARY KEY,
            type TEXT,
            region TEXT,
            status TEXT
        );

        CREATE TABLE IF NOT EXISTS cpu_metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_id TEXT,
            timestamp TEXT,
            cpu_percent REAL
        );

        CREATE TABLE IF NOT EXISTS memory_metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_id TEXT,
            timestamp TEXT,
            memory_percent REAL
        );

        CREATE TABLE IF NOT EXISTS error_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_id TEXT,
            timestamp TEXT,
            level TEXT,
            message TEXT
        );

        CREATE TABLE IF NOT EXISTS cost_metrics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_id TEXT,
            date TEXT,
            cost_usd REAL
        );
    """)
    conn.commit()


def generate(days=30):
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)

    conn = sqlite3.connect(DB_PATH)
    create_tables(conn)

    now = datetime.utcnow()

    # Services
    for s in SERVICES:
        conn.execute(
            "INSERT INTO services VALUES (?, ?, ?, ?)",
            (s['id'], s['type'], s['region'], 'running')
        )

    # Metrics per service per hour
    for s in SERVICES:
        sid = s['id']
        # ml-pipeline runs hot
        cpu_base = 70 if sid == 'ml-pipeline' else random.randint(20, 50)
        mem_base = 60 if sid == 'database' else random.randint(30, 55)

        for h in range(days * 24):
            ts = (now - timedelta(hours=h)).strftime('%Y-%m-%d %H:%M:%S')

            cpu = min(100, max(0, cpu_base + random.gauss(0, 10)))
            mem = min(100, max(0, mem_base + random.gauss(0, 8)))

            conn.execute(
                "INSERT INTO cpu_metrics (service_id, timestamp, cpu_percent) VALUES (?, ?, ?)",
                (sid, ts, round(cpu, 1))
            )
            conn.execute(
                "INSERT INTO memory_metrics (service_id, timestamp, memory_percent) VALUES (?, ?, ?)",
                (sid, ts, round(mem, 1))
            )

        # Error logs — payment-service gets more errors
        error_count = 80 if sid == 'payment-service' else random.randint(5, 30)
        for _ in range(error_count):
            ts = (now - timedelta(hours=random.randint(0, days * 24))).strftime('%Y-%m-%d %H:%M:%S')
            conn.execute(
                "INSERT INTO error_logs (service_id, timestamp, level, message) VALUES (?, ?, ?, ?)",
                (sid, ts, random.choice(['ERROR', 'WARNING']), random.choice(ERROR_TEMPLATES))
            )

        # Daily costs
        for d in range(days):
            date = (now - timedelta(days=d)).strftime('%Y-%m-%d')
            conn.execute(
                "INSERT INTO cost_metrics (service_id, date, cost_usd) VALUES (?, ?, ?)",
                (sid, date, COST_PER_DAY[sid]())
            )

    conn.commit()
    conn.close()
    print(f"Database generated at {DB_PATH}")
    print(f"Services: {len(SERVICES)}")
    print(f"Days of data: {days}")


if __name__ == '__main__':
    generate()
