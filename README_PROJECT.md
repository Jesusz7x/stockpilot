# Inventory System

A lightweight SQLite ledger for products, quantities, stock movements, low-stock alerts, and CSV reports. Quantities change only through validated receive/issue movements; every movement records before/after balances in the same SQLite transaction.

## Run

```sh
python3 inventory.py --db /tmp/shop.sqlite3 add --sku P-001 --name Notebook --category Office --low-stock 5
python3 inventory.py --db /tmp/shop.sqlite3 move 1 receive 20 --reference PO-100
python3 inventory.py --db /tmp/shop.sqlite3 move 1 issue 3 --reference SALE-200
python3 inventory.py --db /tmp/shop.sqlite3 list --low-stock --summary
python3 inventory.py --db /tmp/shop.sqlite3 movements P-001
```

By default the database is `data/inventory.sqlite3` under the current working directory. Back up this file; it contains business records. Product deletion is not provided because it could break ledger history.

## Tests

From repository root: `python3 -m unittest discover -s . -v`.

## Reports and limits

`export products PATH` and `export movements PATH` write CSV. The model tracks units and movement quantities but not cost, valuation, multiple warehouses, supplier/customer accounts, or user permissions. This is a local demonstration, not a multi-user production system.

## License

MIT; see repository `LICENSE`.
