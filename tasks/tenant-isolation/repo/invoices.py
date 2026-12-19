from dataclasses import dataclass


@dataclass(frozen=True)
class Session:
    tenant_id: str
    admin: bool = False


@dataclass(frozen=True)
class Invoice:
    tenant_id: str
    body: str


def export(records, session, invoice_id):
    invoice = records.get(invoice_id)
    if invoice is None:
        raise LookupError("unavailable")
    return invoice.body
