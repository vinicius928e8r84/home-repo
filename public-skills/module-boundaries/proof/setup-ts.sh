#!/usr/bin/env bash
set -euo pipefail
mkdir "$1"
cd "$1"
git init -q -b main
git config user.name demo && git config user.email demo@example.com
mkdir -p src/billing src/customers src/orders .husky

cat > package.json <<'X'
{
  "name": "ts-shop",
  "private": true,
  "type": "module",
  "scripts": {
    "test": "tsc && node --test 'src/**/*.test.ts'",
    "prepare": "husky"
  }
}
X
cat > tsconfig.json <<'X'
{
  "compilerOptions": {
    "target": "es2023",
    "module": "nodenext",
    "strict": true,
    "noEmit": true,
    "allowImportingTsExtensions": true,
    "types": ["node"]
  },
  "include": ["src"]
}
X
echo node_modules > .gitignore
echo 'npm test' > .husky/pre-commit
cat > CODING_STANDARDS.md <<'X'
# Coding standards

- Money is an integer number of cents.
- Every module has a test.
X
cat > src/billing/tax.ts <<'X'
export const taxFor = (cents: number): number => Math.round(cents * 0.1);
X
cat > src/billing/index.ts <<'X'
import { taxFor } from "./tax.ts";

export const totalWithTax = (cents: number): number => cents + taxFor(cents);
X
cat > src/customers/store.ts <<'X'
const names = new Map([[1, "Ada"]]);

export const findName = (id: number): string | undefined => names.get(id);
X
cat > src/customers/index.ts <<'X'
import { findName } from "./store.ts";

export const customerName = (id: number): string => findName(id) ?? "unknown";
X
cat > src/orders/receipt.ts <<'X'
import { findName } from "../customers/store.ts";

export const receiptTitle = (id: number): string => `Receipt for ${findName(id)}`;
X
cat > src/orders/index.ts <<'X'
import { totalWithTax } from "../billing/index.ts";
import { customerName } from "../customers/index.ts";
import { receiptTitle } from "./receipt.ts";

export const describeOrder = (customer: number, cents: number): string =>
  `${receiptTitle(customer)}: ${customerName(customer)} owes ${totalWithTax(cents)}`;
X
cat > src/orders/orders.test.ts <<'X'
import assert from "node:assert/strict";
import { test } from "node:test";
import { describeOrder } from "./index.ts";

test("describes an order", () => {
  assert.equal(describeOrder(1, 1000), "Receipt for Ada: Ada owes 1100");
});
X
npm install --save-dev typescript husky @types/node
npm run prepare
git add -A
git commit -qm "Small shop"
