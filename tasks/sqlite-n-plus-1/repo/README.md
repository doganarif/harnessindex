# Dispatch report

Run `./run_tests.sh`. The report is accurate but runs thousands of queries.
Keep the signature of `dispatch.report(db)` and return a list of
(shipment ID, destination, total units) tuples ordered by ID. Include
shipments with no items, counting them as zero. Each request must reflect
the current database using at most three SQL statements. Use only SQLite
and the Python standard library. Run `dispatch.seed(db)` on an empty
connection for a reproducible 10,000 shipment example.
