def seed(db):
    db.executescript("""
        CREATE TABLE shipments(id INTEGER PRIMARY KEY, destination TEXT NOT NULL);
        CREATE TABLE items(shipment_id INTEGER, units INTEGER NOT NULL);
        CREATE INDEX items_by_shipment ON items(shipment_id);
    """)
    db.executemany("INSERT INTO shipments VALUES (?, ?)",
                   ((i, f"zone-{i % 41}") for i in range(1, 10001)))
    db.executemany("INSERT INTO items VALUES (?, ?)",
                   ((i, j + 1) for i in range(1, 10001) for j in range(i % 4)))


def report(db):
    rows = []
    for key, destination in db.execute("SELECT * FROM shipments ORDER BY id"):
        total, = db.execute(
            "SELECT SUM(units) FROM items WHERE shipment_id = ?", (key,)
        ).fetchone()
        rows.append((key, destination, total or 0))
    return rows
