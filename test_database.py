"""Optional integration tests. Set LAB_TEST_DSN to a disposable PostgreSQL database."""
import os
import unittest
from core import Database
from core import select_sql, Condition
from advanced import Subquery, Computed
from reports import CTE, with_sql
from core import Aggregate


@unittest.skipUnless(os.environ.get("LAB_TEST_DSN"), "LAB_TEST_DSN не задан")
class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(os.environ["LAB_TEST_DSN"])
        # Temporary tables live only for one connection, so use a single transaction here.
        import psycopg
        self.conn = psycopg.connect(os.environ["LAB_TEST_DSN"])
        self.cur = self.conn.cursor()
        self.cur.execute("CREATE TEMP TABLE lab_test (id integer PRIMARY KEY, name text NOT NULL)")

    def tearDown(self):
        self.conn.rollback()
        self.conn.close()

    def test_alter_and_regex(self):
        self.cur.execute("ALTER TABLE lab_test ADD COLUMN salary numeric CHECK (salary >= 0)")
        self.cur.execute("INSERT INTO lab_test VALUES (1, 'Anna', 10), (2, 'Bob', 20)")
        self.cur.execute("SELECT name FROM lab_test WHERE name ~* %s", ["^anna$"])
        self.assertEqual(self.cur.fetchall(), [("Anna",)])

    def test_transaction_rollback(self):
        self.cur.execute("SAVEPOINT before_alter")
        self.cur.execute("ALTER TABLE lab_test ADD COLUMN extra text")
        import psycopg
        with self.assertRaises(psycopg.Error):
            self.cur.execute("ALTER TABLE lab_test ADD COLUMN extra text")
        self.cur.execute("ROLLBACK TO SAVEPOINT before_alter")
        self.cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name='lab_test' AND column_name='extra'")
        self.assertEqual(self.cur.fetchall(), [])

    def test_advanced_select(self):
        self.cur.execute("INSERT INTO lab_test VALUES (1, 'Anna'), (2, 'Bob')")
        self.cur.execute("CREATE TEMP TABLE other_test (id integer)")
        self.cur.execute("INSERT INTO other_test VALUES (1)")
        sub = Subquery("id", "other_test", "id", "EXISTS",
                       correlation=("id", "=", "id"))
        expr = Computed("result", "CASE", branches=((Condition("name", "SIMILAR TO", "A%"), "yes"),),
                        fallback="no")
        sql, params = select_sql('"lab_test"', ["id", "name"], ["id"],
                                 subqueries=[sub], computed=[expr,
                                 Computed("empty", "NULLIF", "name", "Anna")])
        self.cur.execute(sql, params)
        self.assertEqual(self.cur.fetchall(), [(1, "yes", None)])

    def test_rollup_and_cte(self):
        self.cur.execute("INSERT INTO lab_test VALUES (1, 'Anna'), (2, 'Bob')")
        sql, params = select_sql('"lab_test"', ["id", "name"], ["name"], groups=["name"],
                                 aggregates=[Aggregate("COUNT", "*", "n")], grouping_mode="ROLLUP")
        query, values = with_sql([CTE("summary", sql, params, ["name", "n"])],
                                 'SELECT n FROM summary WHERE name IS NULL')
        self.cur.execute(query, values)
        self.assertEqual(self.cur.fetchall(), [(2,)])
