# Copyright 2026 Zuhal Karadavut
# SPDX-License-Identifier: Apache-2.0

"""Regression tests for PostgreSQL ALTER COLUMN TYPE with domains, schemas, arrays, and inheritance."""

from __future__ import annotations

import sqlite3
import unittest

from schema_gate import scan_sql_text

from sql_rewrite_scorecard.postgres_ddl import PostgresSchema, load_postgres_schema


class TestPostgresAlterTypeEdgeCases(unittest.TestCase):
    def _rule10_blocked(self, ddl: str) -> None:
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        load_postgres_schema(conn, ddl)
        findings = scan_sql_text(conn, "SELECT * FROM t WHERE x = x", rules="rule10")
        self.assertEqual(len(findings), 1)
        self.assertFalse(findings[0].allowed)

    def test_multiword_type_double_precision_array_not_matched_to_double_domain(self) -> None:
        for stmt in (
            "CREATE TABLE t (x double precision[]);",
            "CREATE TABLE t (x double precision);",
            "CREATE TABLE t (x INTEGER); ALTER TABLE t ALTER COLUMN x TYPE double precision[];",
            "CREATE TABLE t (x INTEGER); ALTER TABLE t ALTER COLUMN x SET DATA TYPE double precision;",
        ):
            with self.subTest(stmt=stmt):
                ddl = f'CREATE DOMAIN "double" AS DOUBLE PRECISION NOT NULL;\n{stmt}'
                self._rule10_blocked(ddl)

    def test_explicit_schema_lookup_stays_within_schema(self) -> None:
        for stmt in (
            "CREATE TABLE t (x pg_catalog.int4);",
            "CREATE TABLE t (x INTEGER); ALTER TABLE t ALTER COLUMN x TYPE pg_catalog.int4;",
            "CREATE TABLE t (x INTEGER); ALTER TABLE t ALTER COLUMN x SET DATA TYPE pg_catalog.int4;",
        ):
            with self.subTest(stmt=stmt):
                ddl = f"CREATE DOMAIN public.int4 AS INTEGER NOT NULL;\n{stmt}"
                self._rule10_blocked(ddl)

        # Positive controls: explicit public.int4 and unqualified int4 still resolve public.int4
        ddl_pos = """
        CREATE DOMAIN public.int4 AS INTEGER NOT NULL;
        CREATE TABLE t (a pg_catalog.int4, b public.int4, c int4);
        """
        schema = PostgresSchema()
        schema.read(ddl_pos)
        cols = schema.tables[None, "t"].columns
        self.assertFalse(cols["a"].not_null)
        self.assertTrue(cols["b"].not_null)
        self.assertTrue(cols["c"].not_null)

    def test_multiple_parents_preserve_explicit_not_null_on_domain_drop(self) -> None:
        for parents in ("p1, p2", "p2, p1"):
            with self.subTest(parents=parents):
                ddl = f"""
                CREATE DOMAIN pos_int AS INTEGER NOT NULL;
                CREATE TABLE p1 (x pos_int);
                CREATE TABLE p2 (x pos_int NOT NULL);
                CREATE TABLE child () INHERITS ({parents});
                ALTER DOMAIN pos_int DROP NOT NULL;
                """
                schema = PostgresSchema()
                schema.read(ddl)
                self.assertFalse(schema.tables[None, "p1"].columns["x"].not_null)
                self.assertTrue(schema.tables[None, "p2"].columns["x"].not_null)
                self.assertTrue(schema.tables[None, "child"].columns["x"].not_null)

    def test_parent_type_change_preserves_explicit_not_null_in_inheritance(self) -> None:
        child_own_ddl = """
        CREATE DOMAIN pos_int AS INTEGER NOT NULL;
        CREATE TABLE parent (x pos_int);
        CREATE TABLE child (x pos_int NOT NULL) INHERITS (parent);
        ALTER TABLE parent ALTER COLUMN x TYPE INTEGER;
        """
        schema_child = PostgresSchema()
        schema_child.read(child_own_ddl)
        self.assertFalse(schema_child.tables[None, "parent"].columns["x"].not_null)
        self.assertTrue(schema_child.tables[None, "child"].columns["x"].not_null)

        parent_own_ddl = """
        CREATE DOMAIN pos_int AS INTEGER NOT NULL;
        CREATE TABLE parent (x pos_int NOT NULL);
        CREATE TABLE child () INHERITS (parent);
        ALTER TABLE parent ALTER COLUMN x SET DATA TYPE INTEGER;
        """
        schema_parent = PostgresSchema()
        schema_parent.read(parent_own_ddl)
        self.assertTrue(schema_parent.tables[None, "parent"].columns["x"].not_null)
        self.assertTrue(schema_parent.tables[None, "child"].columns["x"].not_null)


if __name__ == "__main__":
    unittest.main()
