# Account ledger

Several workers apply credits and adjustments to a shared in-memory book.
Under load, the final balance can omit some adjustments. Fix the data race
and preserve the public API.

- A new account starts at zero. Balances use signed integer cents.
- Each `Update` must call its adjustment exactly once, store the result and
  return the new balance as one atomic operation on that account.
- `Balance` and `Update` must be safe to call concurrently.
- An adjustment may block. Other accounts must still accept updates and
  balance checks while it waits. Callers never reenter the same account
  from an adjustment.

Run `./run_tests.sh` from this directory. The basic examples cover sequential
use. Use `go test -race` to check concurrent tests you add.
