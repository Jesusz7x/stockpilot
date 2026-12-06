#!/usr/bin/env python3
"""Small-business inventory ledger backed by local SQLite."""
from __future__ import annotations

import argparse
import csv
from contextlib import closing
import os
import sqlite3
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

SCHEMA = """CREATE TABLE IF NOT EXISTS products (
 id INTEGER PRIMARY KEY, sku TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
 category TEXT NOT NULL DEFAULT '', unit TEXT NOT NULL DEFAULT 'unit',
 quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity >= 0),
 low_stock INTEGER NOT NULL DEFAULT 0 CHECK(low_stock >= 0), active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS movements (
 id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id),
 kind TEXT NOT NULL CHECK(kind IN ('receive','issue')), quantity INTEGER NOT NULL CHECK(quantity > 0),
 before_quantity INTEGER NOT NULL CHECK(before_quantity >= 0), after_quantity INTEGER NOT NULL CHECK(after_quantity >= 0),
 reference TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);"""


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    return db


def add_product(db, sku: str, name: str, category="", unit="unit", low_stock=0) -> int:
    sku, name = sku.strip(), name.strip()
    if not sku or not name:
        raise ValueError("sku and name are required")
    if not isinstance(low_stock, int) or isinstance(low_stock, bool) or low_stock < 0:
        raise ValueError("low_stock threshold must be a non-negative integer")
    if not unit.strip():
        raise ValueError("unit cannot be empty")
    try:
        cursor = db.execute("INSERT INTO products (sku,name,category,unit,low_stock) VALUES (?,?,?,?,?)", (sku, name, category.strip(), unit.strip(), low_stock))
        db.commit()
    except sqlite3.IntegrityError as exc:
        db.rollback()
        if "UNIQUE" in str(exc):
            raise ValueError(f"SKU already exists: {sku}") from exc
        raise
    return int(cursor.lastrowid)


def update_product(db, product_id: int, *, name=None, category=None, unit=None, low_stock=None) -> None:
    changes = {}
    if name is not None:
        if not name.strip(): raise ValueError("name cannot be empty")
        changes["name"] = name.strip()
    if category is not None: changes["category"] = category.strip()
    if unit is not None:
        if not unit.strip(): raise ValueError("unit cannot be empty")
        changes["unit"] = unit.strip()
    if low_stock is not None:
        if not isinstance(low_stock, int) or isinstance(low_stock, bool) or low_stock < 0: raise ValueError("low_stock threshold must be a non-negative integer")
        changes["low_stock"] = low_stock
    if not changes: raise ValueError("provide at least one field to update")
    assignments = ", ".join(f"{key}=?" for key in changes)
    cursor = db.execute(f"UPDATE products SET {assignments} WHERE id=?", [*changes.values(), product_id])
    if not cursor.rowcount: raise ValueError(f"no product with id {product_id}")
    db.commit()


def move_stock(db, product_id: int, kind: str, quantity: int, reference="", note="") -> int:
    if kind not in ("receive", "issue"):
        raise ValueError("movement kind must be receive or issue")
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
        raise ValueError("movement quantity must be a positive integer")
    try:
        db.execute("BEGIN IMMEDIATE")
        product = db.execute("SELECT quantity FROM products WHERE id=? AND active=1", (product_id,)).fetchone()
        if product is None: raise ValueError(f"no active product with id {product_id}")
        before = product["quantity"]
        after = before + quantity if kind == "receive" else before - quantity
        if after < 0: raise ValueError(f"insufficient stock: have {before}, requested {quantity}")
        db.execute("UPDATE products SET quantity=? WHERE id=?", (after, product_id))
        cursor = db.execute("INSERT INTO movements (product_id,kind,quantity,before_quantity,after_quantity,reference,note) VALUES (?,?,?,?,?,?,?)", (product_id, kind, quantity, before, after, reference.strip(), note.strip()))
        db.commit()
        return int(cursor.lastrowid)
    except Exception:
        db.rollback()
        raise


def list_products(db, *, search="", low_only=False):
    clauses, params = ["active=1"], []
    if search:
        clauses.append("(sku LIKE ? OR name LIKE ? OR category LIKE ?)")
        params.extend([f"%{search}%"] * 3)
    if low_only:
        clauses.append("quantity <= low_stock")
    return db.execute("SELECT * FROM products WHERE " + " AND ".join(clauses) + " ORDER BY name COLLATE NOCASE", params).fetchall()


def export_products(db, destination: Path) -> None:
    fields = ("id", "sku", "name", "category", "unit", "quantity", "low_stock", "active")
    write_csv(destination, fields, (dict(row) for row in db.execute("SELECT " + ",".join(fields) + " FROM products ORDER BY id")))


def export_movements(db, destination: Path) -> None:
    fields = ("id", "sku", "product", "kind", "quantity", "before_quantity", "after_quantity", "reference", "note", "created_at")
    write_csv(destination, fields, (dict(row) for row in db.execute("SELECT m.id,p.sku,p.name AS product,m.kind,m.quantity,m.before_quantity,m.after_quantity,m.reference,m.note,m.created_at FROM movements m JOIN products p ON p.id=m.product_id ORDER BY m.id")))


def write_csv(destination: Path, fields, rows) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent, delete=False, mode="w", encoding="utf-8", newline="") as stream:
            temporary = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("data/inventory.sqlite3"))
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("add", help="register a product")
    add.add_argument("--sku", required=True); add.add_argument("--name", required=True); add.add_argument("--category", default=""); add.add_argument("--unit", default="unit"); add.add_argument("--low-stock", type=int, default=0)
    edit = sub.add_parser("update", help="edit product details or alert threshold")
    edit.add_argument("id", type=int); edit.add_argument("--name"); edit.add_argument("--category"); edit.add_argument("--unit"); edit.add_argument("--low-stock", type=int)
    move = sub.add_parser("move", help="record a stock receive/issue")
    move.add_argument("id", type=int); move.add_argument("kind", choices=("receive","issue")); move.add_argument("quantity", type=int); move.add_argument("--reference", default=""); move.add_argument("--note", default="")
    listing = sub.add_parser("list"); listing.add_argument("--search", default=""); listing.add_argument("--low-stock", action="store_true"); listing.add_argument("--summary", action="store_true")
    movements = sub.add_parser("movements"); movements.add_argument("sku")
    export = sub.add_parser("export"); export.add_argument("kind", choices=("products","movements")); export.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    try:
        with closing(connect(args.db)) as db:
            if args.command == "add":
                print(f"Created product #{add_product(db,args.sku,args.name,args.category,args.unit,args.low_stock)}.")
            elif args.command == "update":
                update_product(db,args.id,name=args.name,category=args.category,unit=args.unit,low_stock=args.low_stock); print(f"Updated product #{args.id}.")
            elif args.command == "move":
                print(f"Recorded movement #{move_stock(db,args.id,args.kind,args.quantity,args.reference,args.note)}.")
            elif args.command == "movements":
                rows=db.execute("SELECT m.* FROM movements m JOIN products p ON p.id=m.product_id WHERE p.sku=? ORDER BY m.id DESC",(args.sku,)).fetchall()
                for row in rows: print(f"#{row['id']} {row['kind']} {row['quantity']} | {row['before_quantity']} -> {row['after_quantity']} | {row['reference'] or '-'} | {row['created_at']}")
                print(f"{len(rows)} movement(s).")
            elif args.command == "export":
                if args.path.resolve() == args.db.resolve(): raise ValueError("CSV export path must differ from the SQLite database")
                if args.path.exists():
                    try: answer=input(f"Replace existing file {args.path}? [y/N] ").strip().lower()
                    except EOFError: answer=""
                    if answer not in ("y","yes"):
                        print("No file exported.");return 0
                (export_products if args.kind=="products" else export_movements)(db,args.path); print(f"Exported {args.kind} to {args.path}.")
            else:
                rows=list_products(db,search=args.search,low_only=args.low_stock)
                for row in rows: print(f"#{row['id']} | {row['sku']} | {row['name']} | {row['quantity']} {row['unit']} | low threshold {row['low_stock']} | {row['category'] or '-'}")
                print(f"{len(rows)} product(s).")
                if args.summary:
                    summary=db.execute("SELECT COUNT(*) products, COALESCE(SUM(quantity),0) units FROM products WHERE active=1").fetchone()
                    low=db.execute("SELECT COUNT(*) FROM products WHERE active=1 AND quantity<=low_stock").fetchone()[0]
                    print(f"Active products: {summary['products']} | units: {summary['units']} | low-stock alerts: {low}")
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"error: {exc}",file=sys.stderr); return 2
    return 0


if __name__ == "__main__": raise SystemExit(main())
