package ledger_test

import (
	"sync"
	"testing"
	"time"

	"example.test/ledger"
)

func TestConcurrentPostings(t *testing.T) {
	const workers = 24
	b := ledger.NewBook()
	start := make(chan struct{})
	var ready sync.WaitGroup
	ready.Add(workers)
	results := make(chan int, workers)
	for i := 0; i < workers; i++ {
		go func() {
			ready.Done()
			<-start
			calls := 0
			amount := b.Update("shared", func(cents int) int {
				calls++
				return cents + 1
			})
			if calls != 1 {
				t.Errorf("adjustment called %d times", calls)
			}
			if got := b.Balance("shared"); got < amount || got > workers {
				t.Errorf("balance %d after posting %d", got, amount)
			}
			results <- amount
		}()
	}
	ready.Wait()
	close(start)

	seen := make(map[int]bool)
	for i := 0; i < workers; i++ {
		amount := <-results
		if amount < 1 || amount > workers || seen[amount] {
			t.Errorf("unexpected posting result %d", amount)
		}
		seen[amount] = true
	}
	if got := b.Balance("shared"); got != workers {
		t.Errorf("final balance %d, want %d", got, workers)
	}
}

func TestIndependentAccounts(t *testing.T) {
	b := ledger.NewBook()
	entered := make(chan struct{})
	release := make(chan struct{})
	first := make(chan int, 1)
	second := make(chan int, 1)
	go func() {
		first <- b.Update("receipts", func(cents int) int {
			close(entered)
			<-release
			return cents + 30
		})
	}()

	<-entered
	go func() {
		b.Update("fees", func(cents int) int { return cents - 5 })
		second <- b.Balance("fees")
	}()

	// The second account must finish before the first can be released.
	select {
	case got := <-second:
		if got != -5 {
			t.Errorf("fees %d, want -5", got)
		}
	case <-time.After(5 * time.Second):
		t.Error("unrelated account blocked by a pending adjustment")
	}
	close(release)
	if got := <-first; got != 30 || b.Balance("receipts") != 30 {
		t.Errorf("receipts %d, want 30", got)
	}
}
