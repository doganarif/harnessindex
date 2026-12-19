package ledger

import "sync"

type account struct {
	cents int
}

// Book tracks account balances in cents.
type Book struct {
	mu       sync.Mutex
	accounts map[string]*account
}

func NewBook() *Book {
	return &Book{accounts: make(map[string]*account)}
}

func (b *Book) lookup(id string) *account {
	b.mu.Lock()
	defer b.mu.Unlock()
	if b.accounts[id] == nil {
		b.accounts[id] = new(account)
	}
	return b.accounts[id]
}

// Update applies adjust once and returns the resulting balance.
func (b *Book) Update(id string, adjust func(int) int) int {
	a := b.lookup(id)
	a.cents = adjust(a.cents)
	return a.cents
}

func (b *Book) Balance(id string) int {
	return b.lookup(id).cents
}
