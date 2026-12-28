package orderbook

import (
	"testing"
)

func TestCancelOrder(t *testing.T) {
	ob := NewOrderBook()
	ob.AddOrder(100.0, "bid1", true)
	ob.AddOrder(101.0, "ask1", false)

	// Test cancelling a bid
	if err := ob.CancelOrder("bid1"); err != nil {
		t.Errorf("Expected no error, got %v", err)
	}
	if _, exists := ob.bids[100.0]; exists {
		t.Errorf("Bid level should be removed")
	}

	// Test cancelling an ask
	if err := ob.CancelOrder("ask1"); err != nil {
		t.Errorf("Expected no error, got %v", err)
	}
	if _, exists := ob.tasks[101.0]; exists {
		t.Errorf("Ask level should be removed")
	}

	// Test cancelling an unknown order
	if err := ob.CancelOrder("unknown"); err != ErrOrderNotFound {
		t.Errorf("Expected ErrOrderNotFound, got %v", err)
	}
}

func TestClosedBook(t *testing.T) {
	ob := NewOrderBook()
	ob.Close()

	// Test adding an order to a closed book
	if err := ob.AddOrder(100.0, "bid1", true); err != ErrBookClosed {
		t.Errorf("Expected ErrBookClosed, got %v", err)
	}

	// Test cancelling an order from a closed book
	if err := ob.CancelOrder("bid1"); err != ErrBookClosed {
		t.Errorf("Expected ErrBookClosed, got %v", err)
	}
}

func TestSnapshotImmutability(t *testing.T) {
	ob := NewOrderBook()
	ob.AddOrder(100.0, "bid1", true)
	ob.AddOrder(101.0, "ask1", false)
	bids, tasks := ob.Snapshot()

	// Test modifying snapshot does not affect original order book
	bids[100.0] = append(bids[100.0], "bid2")
	tasks[101.0] = append(tasks[101.0], "ask2")
	if len(ob.bids[100.0]) != 1 || len(ob.tasks[101.0]) != 1 {
		t.Errorf("Original order book should not be modified")
	}
}
