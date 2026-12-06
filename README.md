# StockPilot — Local Inventory Ledger

A small Python and SQLite inventory tool for a small-business demonstration. It records products, receipts, issues, quantity balances, low-stock alerts, and CSV exports.

[Browser demo](https://jacobo-digital-lab-jesusz7x.vercel.app/demo/stockpilot/) · [Portfolio](https://jacobo-digital-lab-jesusz7x.vercel.app/)

The browser demo uses sample data. Run the CLI locally to work with a SQLite ledger and export CSV reports.

## Requirements

Python 3.10+; no third-party dependencies. Follow the CLI examples in `README_PROJECT.md` or run `python3 inventory.py --help`.

## Tests

Run `python3 -m unittest discover -s . -v`. The tests use temporary SQLite databases.

## Data and security

Database files are created locally and excluded from Git. The tool does not provide users, authentication, network access, inventory valuation, or multiple warehouses. Protect business data and maintain backups.

## Sample records

Only fictional/synthetic examples are used.

MIT license.

---

# StockPilot — registro de inventario local

Herramienta pequeña de inventario en Python y SQLite para demostración de un negocio. Registra productos, entradas/salidas, balances, alertas de bajo stock y exportaciones CSV.

Requisitos: Python 3.10+, sin dependencias externas. Ejecuta `python3 inventory.py --help` para ver comandos y `python3 -m unittest discover -s . -v` para correr pruebas con bases SQLite temporales. La base local se excluye de Git. No incluye usuarios, autenticación, red, valoración ni múltiples almacenes. Usa datos ficticios.

Licencia MIT.
