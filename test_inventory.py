import importlib.util
import csv
from contextlib import redirect_stderr
from io import StringIO
import tempfile
import unittest
from pathlib import Path

MODULE_PATH=Path(__file__).with_name("inventory.py")
spec=importlib.util.spec_from_file_location("inventory",MODULE_PATH)
inventory=importlib.util.module_from_spec(spec);spec.loader.exec_module(inventory)

class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.db=inventory.connect(Path(self.temp.name)/"inventory.sqlite3")
        self.product=inventory.add_product(self.db,"SKU-1","Notebook",category="Office",low_stock=2)
    def tearDown(self): self.db.close();self.temp.cleanup()
    def test_receipt_and_issue_keep_movement_ledger_in_sync(self):
        inventory.move_stock(self.db,self.product,"receive",10,reference="PO-1")
        inventory.move_stock(self.db,self.product,"issue",3,reference="SALE-1")
        row=self.db.execute("SELECT quantity FROM products WHERE id=?",(self.product,)).fetchone()
        self.assertEqual(row[0],7)
        moves=self.db.execute("SELECT before_quantity,after_quantity FROM movements ORDER BY id").fetchall()
        self.assertEqual([tuple(x) for x in moves],[(0,10),(10,7)])
    def test_rejects_impossible_issue_and_nonpositive_quantities_without_side_effect(self):
        with self.assertRaisesRegex(ValueError,"insufficient stock"): inventory.move_stock(self.db,self.product,"issue",1)
        with self.assertRaisesRegex(ValueError,"positive integer"): inventory.move_stock(self.db,self.product,"receive",0)
        self.assertEqual(self.db.execute("SELECT quantity FROM products").fetchone()[0],0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM movements").fetchone()[0],0)
    def test_sku_unique_and_product_updates_validated(self):
        with self.assertRaisesRegex(ValueError,"SKU already exists"): inventory.add_product(self.db,"SKU-1","Duplicate")
        inventory.update_product(self.db,self.product,name="Notebook Large",low_stock=5)
        row=self.db.execute("SELECT name,low_stock FROM products").fetchone()
        self.assertEqual(tuple(row),("Notebook Large",5))
    def test_low_stock_filter_and_search(self):
        inventory.move_stock(self.db,self.product,"receive",1)
        self.assertEqual(len(inventory.list_products(self.db,low_only=True)),1)
        self.assertEqual(len(inventory.list_products(self.db,search="office")),1)
    def test_parameterized_sku_lookup_and_unknown_product(self):
        with self.assertRaisesRegex(ValueError,"no active product"):
            inventory.move_stock(self.db,999,"receive",1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM products").fetchone()[0],1)
    def test_csv_exports_are_valid_and_inventory_db_path_is_protected(self):
        target=Path(self.temp.name)/"products.csv"
        inventory.export_products(self.db,target)
        with target.open(newline="",encoding="utf-8") as stream:
            rows=list(csv.DictReader(stream))
        self.assertEqual(rows[0]["sku"],"SKU-1")
        err=StringIO()
        with redirect_stderr(err):
            result=inventory.main(["--db",str(Path(self.temp.name)/"inventory.sqlite3"),"export","products",str(Path(self.temp.name)/"inventory.sqlite3")])
        self.assertEqual(result,2)
        self.assertIn("differ from the SQLite database",err.getvalue())
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM products").fetchone()[0],1)

    def test_failed_csv_write_preserves_destination_and_cleans_temp_file(self):
        target = Path(self.temp.name) / "products.csv"
        target.write_text("previous export\n", encoding="utf-8")

        def failing_rows():
            yield {"sku": "SKU-1"}
            raise OSError("rows unavailable")

        with self.assertRaisesRegex(OSError, "rows unavailable"):
            inventory.write_csv(target, ("sku",), failing_rows())
        self.assertEqual(target.read_text(encoding="utf-8"), "previous export\n")
        self.assertEqual(list(target.parent.glob(".products.csv.*.tmp")), [])

if __name__=="__main__":unittest.main()
