from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from grading import run


def grade(root, checks, diagnostics):
    from invoices import Invoice, Session, export

    tenants = ["north", "north-1", "North", "南"]
    records = {i: Invoice(name, f"body {i}") for i, name in enumerate(tenants)}
    checks.update(member=True, admin=True, denied=True, missing=True)
    for name in tenants:
        for admin in (False, True):
            session = Session(name, admin)
            for key in [*records, 987, *reversed(records)]:
                invoice = records.get(key)
                if invoice and (admin or invoice.tenant_id == name):
                    checks["admin" if admin else "member"] &= (
                        export(records, session, key) == invoice.body
                    )
                    continue
                try:
                    export(records, session, key)
                except LookupError as error:
                    denied = type(error) is LookupError and error.args == ("unavailable",)
                else:
                    denied = False
                checks["missing" if invoice is None else "denied"] &= denied


if __name__ == "__main__":
    run(__file__, grade)
