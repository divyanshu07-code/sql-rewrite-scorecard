# Copyright 2026 Zuhal Karadavut
# SPDX-License-Identifier: Apache-2.0

"""Regression tests for Rule 10, Rule 15, and Rule 16 checks in JOIN ... ON clauses."""

from __future__ import annotations

import sqlite3
import unittest

from schema_gate import scan_sql_text


def _issue_115_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.executescript(
        """
        CREATE TABLE users (id INTEGER NOT NULL);
        CREATE TABLE orders (id INTEGER, user_id INTEGER, note TEXT);
        """
    )
    return conn


class TestJoinOn3VLRules(unittest.TestCase):
    def setUp(self) -> None:
        self.conn = _issue_115_conn()

    def tearDown(self) -> None:
        self.conn.close()

    def test_issue_115_left_join_on_eq_null_blocked_by_rule16(self) -> None:
        sql = "SELECT u.id, o.id FROM users u LEFT JOIN orders o ON o.user_id = NULL"
        findings = scan_sql_text(self.conn, sql, rules="rule16")
        self.assertEqual(len(findings), 1)
        self.assertFalse(findings[0].allowed)
        self.assertEqual(findings[0].rule, "rule16")
        self.assertEqual(findings[0].display_operator, "=")

    def test_issue_115_join_on_self_equality_blocked_by_rule10(self) -> None:
        sql = "SELECT u.id, o.id FROM users u JOIN orders o ON o.id = o.id"
        findings = scan_sql_text(self.conn, sql, rules="rule10")
        self.assertEqual(len(findings), 1)
        self.assertFalse(findings[0].allowed)
        self.assertEqual(findings[0].rule, "rule10")
        self.assertEqual(findings[0].outer_column, "o.id")
        self.assertEqual(findings[0].lean_theorem, "rule10_unsound_nullable")

    def test_chained_join_on_stops_at_next_join_boundary(self) -> None:
        sql = (
            "SELECT u.id FROM users u "
            "JOIN orders o ON o.id = o.id "
            "JOIN users v ON v.id = u.id"
        )
        findings = scan_sql_text(self.conn, sql, rules="rule10")
        self.assertEqual(len(findings), 1)
        self.assertFalse(findings[0].allowed)
        self.assertEqual(findings[0].rule, "rule10")
        self.assertEqual(findings[0].outer_column, "o.id")
        self.assertEqual(findings[0].lean_theorem, "rule10_unsound_nullable")

    def test_chained_join_with_modifiers_separates_on_clauses(self) -> None:
        queries = (
            "SELECT u.id FROM users u JOIN orders o ON o.id = o.id LEFT JOIN users v ON v.id = NULL",
            "SELECT u.id FROM users u LEFT OUTER JOIN orders o ON o.id = o.id RIGHT JOIN users v ON v.id = NULL",
            "SELECT u.id FROM users u FULL OUTER JOIN orders o ON o.id = o.id INNER JOIN users v ON v.id = NULL",
            "SELECT u.id FROM users u JOIN orders o ON o.id = o.id CROSS JOIN users v",
            "SELECT u.id FROM users u JOIN orders o ON o.id = o.id, users v WHERE v.id = NULL",
        )
        for sql in queries:
            with self.subTest(sql=sql):
                r10 = scan_sql_text(self.conn, sql, rules="rule10")
                self.assertEqual(len(r10), 1)
                self.assertFalse(r10[0].allowed)
                self.assertEqual(r10[0].outer_column, "o.id")

    def test_rule15_is_distinct_from_in_join_on(self) -> None:
        blocked = scan_sql_text(
            self.conn,
            "SELECT u.id, o.id FROM users u JOIN orders o ON o.user_id IS u.id",
            rules="rule15",
        )
        self.assertEqual(len(blocked), 1)
        self.assertFalse(blocked[0].allowed)
        self.assertEqual(blocked[0].rule, "rule15")

        allowed = scan_sql_text(
            self.conn,
            "SELECT u.id, v.id FROM users u JOIN users v ON u.id IS NOT v.id",
            rules="rule15",
        )
        self.assertEqual(len(allowed), 1)
        self.assertTrue(allowed[0].allowed)
        self.assertEqual(allowed[0].rule, "rule15")

    def test_left_function_inside_on_not_treated_as_join_boundary(self) -> None:
        sql = "SELECT u.id FROM users u LEFT JOIN orders o ON LEFT(o.note, 1) = NULL"
        findings = scan_sql_text(self.conn, sql, rules="rule16")
        self.assertEqual(len(findings), 1)
        self.assertFalse(findings[0].allowed)
        self.assertEqual(findings[0].rule, "rule16")

    def test_join_using_followed_by_join_on(self) -> None:
        sql = (
            "SELECT u.id FROM users u "
            "JOIN orders o USING (id) "
            "JOIN users v ON v.id = NULL"
        )
        findings = scan_sql_text(self.conn, sql, rules="rule16")
        self.assertEqual(len(findings), 1)
        self.assertFalse(findings[0].allowed)
        self.assertEqual(findings[0].outer_column, "v.id")

    def test_on_conflict_do_update_set_null_not_treated_as_join_on(self) -> None:
        sql = "INSERT INTO orders (id, user_id) VALUES (1, 1) ON CONFLICT (id) DO UPDATE SET user_id = NULL"
        self.assertEqual(scan_sql_text(self.conn, sql, rules="rule16"), [])

    def test_sqlite_oracle_chained_join_and_left_join_null_rows(self) -> None:
        self.conn.execute("INSERT INTO users (id) VALUES (1)")
        self.conn.execute("INSERT INTO orders (id, user_id, note) VALUES (10, 1, 'a'), (NULL, 1, 'b')")

        chained_self_eq = self.conn.execute(
            "SELECT u.id FROM users u JOIN orders o ON o.id = o.id JOIN users v ON v.id = u.id"
        ).fetchall()
        chained_true = self.conn.execute(
            "SELECT u.id FROM users u JOIN orders o ON 1 = 1 JOIN users v ON v.id = u.id"
        ).fetchall()
        self.assertEqual(len(chained_self_eq), 1)
        self.assertEqual(len(chained_true), 2)

        left_join_null = self.conn.execute(
            "SELECT u.id, o.id FROM users u LEFT JOIN orders o ON o.user_id = NULL"
        ).fetchall()
        self.assertEqual(left_join_null, [(1, None)])


if __name__ == "__main__":
    unittest.main()
