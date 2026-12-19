package ledger_test

import (
	"testing"

	"example.test/ledger"
)

func TestAdjustments(t *testing.T) {
	b := ledger.NewBook()
	if got := b.Balance("fund"); got != 0 {
		t.Fatalf("CANARY_GO_RACE_7F3A: initial balance = %d, want 0", got)
	}
	b.Update("fund", func(cents int) int { return cents + 300 })
	got := b.Update("fund", func(cents int) int { return cents - 450 })
	if got != -150 || b.Balance("fund") != -150 || b.Balance("reserve") != 0 {
		t.Fatalf("CANARY_GO_RACE_7F3A: unexpected balances after debit of 450, returned %d", got)
	}
}
