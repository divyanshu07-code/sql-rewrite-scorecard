# Copyright 2026 Zuhal Karadavut
# SPDX-License-Identifier: Apache-2.0

import sqlite3
import unittest
from contextlib import closing

from schema_gate import scan_sql_text


class NamedParameterTests(unittest.TestCase):
    def test_parameter_names_do_not_change_predicate_boundaries(self):
        with closing(sqlite3.connect(":memory:")) as conn:
            conn.execute("CREATE TABLE t(x INT, y INT)")
            conn.execute("INSERT INTO t VALUES (1, NULL)")
            for parameter in (":case", "@between", "$case", ":order"):
                with self.subTest(parameter=parameter):
                    sql = f"SELECT x FROM t WHERE x = {parameter} AND y = NULL"
                    self.assertEqual(conn.execute(sql, {parameter[1:]: 1}).fetchall(), [])
                    finding, = scan_sql_text(conn, sql, rules="rule16")
                    self.assertFalse(finding.allowed)
                    self.assertEqual(finding.outer_column, "y")

    def test_postgres_cast_keeps_its_type_name(self):
        from sql_rewrite_scorecard.tokens import tokenize_sql

        self.assertEqual(tokenize_sql("x::int")[-1], ("WORD", "int"))
