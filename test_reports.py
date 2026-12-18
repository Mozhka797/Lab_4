import unittest
from core import select_sql, Aggregate, Condition
from reports import CTE, with_sql, make_view_sql


class ReportsTests(unittest.TestCase):
    def setUp(self):
        self.columns = ["department", "year", "salary"]
        self.agg = Aggregate("SUM", "salary", "total")

    def test_rollup_and_cube(self):
        for mode in ("ROLLUP", "CUBE"):
            sql, params = select_sql('"employees"', self.columns, ["department", "year"],
                                     groups=["year", "department"], aggregates=[self.agg],
                                     grouping_mode=mode)
            self.assertIn(f'GROUP BY {mode} ("year", "department")', sql)
            self.assertEqual(params, [])

    def test_grouping_sets(self):
        sql, params = select_sql('"employees"', self.columns, ["department", "year"],
                                 aggregates=[self.agg], grouping_mode="GROUPING SETS",
                                 grouping_sets=[("department",), ("year",), ()],
                                 having=(self.agg, ">", "0"))
        self.assertIn('GROUP BY GROUPING SETS (("department"), ("year"), ())', sql)
        self.assertEqual(params, ["0"])

    def test_empty_advanced_group(self):
        for mode in ("ROLLUP", "CUBE", "GROUPING SETS"):
            with self.assertRaises(ValueError):
                select_sql('"employees"', self.columns, [], aggregates=[self.agg], grouping_mode=mode)

    def test_unselected_group(self):
        with self.assertRaises(ValueError):
            select_sql('"employees"', self.columns, ["year"], aggregates=[self.agg],
                       grouping_mode="GROUPING SETS", grouping_sets=[("department",)])

    def test_cte_chain(self):
        first = CTE("first", 'SELECT "department" FROM "employees" WHERE "salary" > %s',
                    ["100"], ["department"])
        second = CTE("second", 'SELECT "department" FROM "first" WHERE "department" <> %s',
                     ["none"], ["department"])
        sql, params = with_sql([first, second], 'SELECT * FROM "second" WHERE "department" LIKE %s', ["A%"])
        self.assertTrue(sql.startswith('WITH "first" AS (SELECT'))
        self.assertIn('"second" AS (SELECT "department" FROM "first"', sql)
        self.assertEqual(params, ["100", "none", "A%"])

    def test_cte_invalid(self):
        block = CTE("x", "SELECT 1", [], ["x"])
        for blocks in ([], [block, block]):
            with self.assertRaises(ValueError):
                with_sql(blocks, "SELECT 1")

    def test_create_views(self):
        self.assertEqual(make_view_sql("report", "VIEW", "SELECT 1"), 'CREATE VIEW "report" AS SELECT 1')
        self.assertEqual(make_view_sql("report", "VIEW", "SELECT 1", True),
                         'CREATE OR REPLACE VIEW "report" AS SELECT 1')
        self.assertEqual(make_view_sql("report", "MATERIALIZED VIEW", "SELECT 1"),
                         'CREATE MATERIALIZED VIEW "report" AS SELECT 1')
        with self.assertRaises(ValueError):
            make_view_sql("report", "MATERIALIZED VIEW", "SELECT 1", True)
