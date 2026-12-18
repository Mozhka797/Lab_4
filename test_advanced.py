import unittest
from advanced import Subquery, Computed, enum_sql, composite_sql
from core import Condition, Aggregate, select_sql, TYPES


class AdvancedTests(unittest.TestCase):
    def test_subqueries(self):
        for mode in ("ANY", "ALL", "IN", "NOT IN", "SCALAR", "EXISTS", "NOT EXISTS"):
            sub = Subquery("id", "departments", "id", mode, "=",
                           Condition("name", "LIKE", "%a%"),
                           ("id", "=", "id"))
            sql, params = select_sql('"employees"', ["id"], ["id"], subqueries=[sub])
            self.assertIn("AS outer_row", sql)
            self.assertIn('inner_row."id" = outer_row."id"', sql)
            self.assertEqual(params, ["%a%"])
            if mode != "SCALAR":
                self.assertIn(mode + " (SELECT", sql)

    def test_bad_subquery(self):
        with self.assertRaises(ValueError):
            Subquery("missing", "t", "id", "ALL").sql(["id"])

    def test_similar(self):
        for op in ("SIMILAR TO", "NOT SIMILAR TO"):
            sql, values = Condition("name", op, "(A|B)%").sql()
            self.assertEqual(sql, f'"name" {op} %s')
            self.assertEqual(values, ["(A|B)%"])

    def test_case_multiple_branches(self):
        expr = Computed("label", "CASE", branches=(
            (Condition("salary", ">", "80000"), "high"),
            (Condition("salary", "IS NULL"), "unknown")), fallback="other")
        sql, params = select_sql('"employees"', ["salary"], [], computed=[expr],
                                 order="label")
        self.assertIn('CASE WHEN "salary" > %s THEN %s::text WHEN "salary" IS NULL', sql)
        self.assertEqual(params, ["80000", "high", "unknown", "other"])

    def test_null_functions_and_parameter_order(self):
        sql, params = select_sql('"t"', ["name"], ["name"],
                                 conditions=[Condition("name", "<>", "x")],
                                 computed=[Computed("a", "COALESCE", "name", "fallback"),
                                           Computed("b", "NULLIF", "name", "empty")],
                                 subqueries=[Subquery("name", "t", "name", "ANY",
                                                     condition=Condition("name", "LIKE", "a%"))])
        self.assertIn('COALESCE("name", %s)', sql)
        self.assertIn('NULLIF("name", %s)', sql)
        self.assertEqual(params, ["fallback", "empty", "x", "a%"])

    def test_grouped_computed(self):
        expr = Computed("label", "COALESCE", "dept", "unknown")
        sql, _ = select_sql('"t"', ["dept"], ["dept"], groups=["dept"],
                            aggregates=[Aggregate("COUNT", "*", "n")], computed=[expr])
        self.assertIn('GROUP BY "dept"', sql)
        with self.assertRaises(ValueError):
            select_sql('"t"', ["dept"], [], aggregates=[Aggregate("COUNT", "*", "n")],
                       computed=[expr])

    def test_enum(self):
        self.assertEqual(enum_sql("status", ["new", "it's done"]),
                         """CREATE TYPE lab_sql."status" AS ENUM (E'new', E'it''s done')""")
        with self.assertRaises(ValueError):
            enum_sql("status", ["x", "x"])

    def test_composite(self):
        self.assertEqual(composite_sql("address", [("city", "text"), ("number", "integer")], TYPES),
                         'CREATE TYPE lab_sql."address" AS ("city" text, "number" integer)')
        with self.assertRaises(ValueError):
            composite_sql("address", [("city", "text; DROP TABLE t")], TYPES)
