#!/usr/bin/env bash
set -euo pipefail
mkdir "$1"
cd "$1"
git init -q -b main
git config user.name demo && git config user.email demo@example.com
mkdir -p billing/tax customers/store orders .github/workflows

go mod init example.com/shop
cat > .golangci.yml <<'X'
version: "2"
linters:
  default: standard
X
cat > .github/workflows/ci.yml <<'X'
name: ci
on: [push, pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-go@v7
        with:
          go-version-file: go.mod
      - run: go test ./...
      - uses: golangci/golangci-lint-action@v10
        with:
          version: v2.16.0
X
cat > CODING_STANDARDS.md <<'X'
# Coding standards

- Money is an integer number of cents.
X
cat > billing/tax/tax.go <<'X'
// Package tax holds the tax rate.
package tax

// For returns the tax on an amount in cents.
func For(cents int) int { return cents / 10 }
X
cat > billing/billing.go <<'X'
// Package billing works out what a customer owes.
package billing

import "example.com/shop/billing/tax"

// TotalWithTax returns the amount plus tax, in cents.
func TotalWithTax(cents int) int { return cents + tax.For(cents) }
X
cat > customers/store/store.go <<'X'
// Package store keeps the customer names.
package store

// Names maps a customer id to a name.
var Names = map[int]string{1: "Ada"}
X
cat > customers/customers.go <<'X'
// Package customers knows who the customers are.
package customers

import "example.com/shop/customers/store"

// Name returns the name of a customer.
func Name(id int) string { return store.Names[id] }
X
cat > orders/receipt.go <<'X'
package orders

import "example.com/shop/customers/store"

// ReceiptTitle returns the first line of a receipt.
func ReceiptTitle(id int) string { return "Receipt for " + store.Names[id] }
X
cat > orders/orders.go <<'X'
// Package orders describes what was bought.
package orders

import (
	"fmt"

	"example.com/shop/billing"
	"example.com/shop/customers"
)

// Describe says who owes what.
func Describe(customer, cents int) string {
	return fmt.Sprintf("%s: %s owes %d", ReceiptTitle(customer), customers.Name(customer), billing.TotalWithTax(cents))
}
X
cat > orders/orders_test.go <<'X'
package orders

import "testing"

func TestDescribe(t *testing.T) {
	if got := Describe(1, 1000); got != "Receipt for Ada: Ada owes 1100" {
		t.Fatal(got)
	}
}
X
go test ./...
git add -A
git commit -qm "Small shop"
