from pathlib import Path
import sys
import sqlite3
from time import perf_counter
from contextlib import closing

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from grading import run


def grade(root, checks, diagnostics):
    from dispatch import report, seed

    with closing(sqlite3.connect(":memory:")) as db:
        seed(db)
        expected = [(i, f"zone-{i % 41}", (0, 1, 3, 6)[i % 4]) for i in range(1, 10001)]

        def request(name):
            statements = []
            db.set_trace_callback(statements.append)
            start = perf_counter()
            try:
                rows = report(db)
            finally:
                db.set_trace_callback(None)
            diagnostics[name] = {
                "latency_ms": round((perf_counter() - start) * 1000, 3),
                "queries": len(statements),
            }
            checks[name + "_rows"] = rows == expected
            checks[name + "_budget"] = len(statements) <= 3

        request("full")
        db.execute("INSERT INTO items VALUES (4, 97)")
        db.execute("INSERT INTO shipments VALUES (-8, 'new')")
        expected[3] = (4, "zone-4", 97)
        expected.insert(0, (-8, "new", 0))
        request("changed")
        db.execute("DELETE FROM shipments")
        expected.clear()
        request("empty")


if __name__ == "__main__":
    run(__file__, grade)
