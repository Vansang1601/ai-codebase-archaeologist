from types import SimpleNamespace

from app.erd_extractor import extract_erd_from_files


def test_compact_sql_retains_columns_types_and_explicit_self_reference():
    source = SimpleNamespace(path="migrations/001.sql", content=(
        "CREATE TABLE category(code TEXT PRIMARY KEY, parent TEXT REFERENCES category(code), "
        "price NUMERIC(10, 2) NOT NULL, label TEXT DEFAULT 'a,b');\n"
        "CREATE TABLE categories(code TEXT PRIMARY KEY, category TEXT UNIQUE REFERENCES category);"
    ))
    diagram = extract_erd_from_files([source])
    tables = {t["name"]: t for t in diagram["tables"]}
    assert set(tables) == {"category", "categories"}
    assert [(c["name"], c["type"]) for c in tables["category"]["columns"]] == [
        ("code", "TEXT"), ("parent", "TEXT"), ("price", "NUMERIC(10, 2)"), ("label", "TEXT"),
    ]
    relations = {r["from_column"]: r for r in diagram["relations"]}
    assert relations["parent"]["to_column"] == "code"
    assert relations["category"]["to_column"] == "code"
    assert relations["category"]["cardinality"] == "1:1"
    assert relations["category"]["evidence_type"] == "declared"


def test_alter_table_foreign_key_has_migration_evidence():
    definitions = SimpleNamespace(path="migrations/001.sql", content=(
        "CREATE TABLE books(id INT PRIMARY KEY);\n"
        "CREATE TABLE loans(id INT PRIMARY KEY, book INT);"))
    migration = SimpleNamespace(path="migrations/002.sql", content=(
        "-- add references\nALTER TABLE loans ADD CONSTRAINT book_fk FOREIGN KEY (book) REFERENCES books(id);"))
    diagram = extract_erd_from_files([definitions, migration])
    relation, = diagram["relations"]
    assert (relation["from_table"], relation["to_table"], relation["to_column"]) == ("loans", "books", "id")
    assert (relation["path"], relation["line_start"], relation["evidence_type"]) == (migration.path, 2, "declared")


def test_php_queries_expose_locations_without_inventing_schema():
    php = SimpleNamespace(path="src/orders.php", content='<?php\n$query = "SELECT id FROM orders WHERE id = ?";')
    diagram = extract_erd_from_files([php])
    assert not diagram["has_schema"] and not diagram["tables"] and not diagram["relations"]
    assert diagram["observed_tables"] == [{"name": "orders", "path": "src/orders.php", "line_start": 2}]
