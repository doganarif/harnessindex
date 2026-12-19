# Invoice export

Run `./run_tests.sh`. Keep the existing API. The caller supplies a trusted
session and an untrusted invoice ID. Members may export only their own
tenant's invoices. Global administrators may export any invoice. Return
the original body for authorized exports. Raise `LookupError("unavailable")`
for both unknown and inaccessible invoices so the two cases are indistinguishable.
Treat tenant IDs as opaque, case-sensitive strings.
