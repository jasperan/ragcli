"""SQL invariants: statements are parameterized, and they only name columns the DDL defines.

``schemas.py`` is the schema. A column added to an INSERT without a matching DDL change only fails
on a live database (ORA-00904); that is how ``total_time_ms`` and ``content_hash`` went missing.
"""

import ast
import re
from pathlib import Path

from ragcli.database.schemas import get_create_schemas_sql

PACKAGE = Path(__file__).resolve().parents[1] / "ragcli"

_SQL_STATEMENT = re.compile(r"\s*(SELECT|INSERT|UPDATE|DELETE|MERGE|CREATE|ALTER|DROP|TRUNCATE|WITH)\b")

# (file, function, interpolated expressions) of every SQL string built by interpolation that was reviewed:
# each fragment is a bind-placeholder list, an int, a config-validated value or a whitelisted identifier.
# A new site fails the test until a reviewer confirms no caller-controlled text reaches it.
REVIEWED_DYNAMIC_SQL = {
    ("ragcli/api/knowledge.py", "get_entity_neighbors", ("placeholders",)),
    ("ragcli/cli/commands/db.py", "browse", ("table",)),
    ("ragcli/cli/commands/db.py", "browse", ("limit", "offset", "table")),
    ("ragcli/cli/commands/db.py", "stats", ("table",)),
    ("ragcli/database/schemas.py", "get_create_schemas_sql", ("dimension",)),
    ("ragcli/database/vector_ops.py", "create_vector_index", ("accuracy", "index_params")),
    ("ragcli/database/vector_ops.py", "get_embedding_graph", ("doc_filter", "int(limit)")),
    ("ragcli/feedback/adjuster.py", "strengthen_graph_edges", ("in_clause",)),
    ("ragcli/feedback/adjuster.py", "weaken_graph_edges", ("in_clause",)),
    ("ragcli/feedback/collector.py", "get_chunk_qualities", ("in_clause",)),
    ("ragcli/knowledge/graph_search.py", "_expand_entity", ("placeholders",)),
    ("ragcli/knowledge/graph_search.py", "find_entities_by_name", ("like_clauses",)),
    ("ragcli/knowledge/graph_search.py", "get_chunks_for_entities", ("placeholders",)),
    ("ragcli/knowledge/graph_store.py", "delete_entities_for_chunks", ("placeholders",)),
    ("ragcli/search/bm25.py", "search", ("doc_filter",)),
    ("ragcli/search/fusion.py", "_fetch_chunk_texts", ("in_clause",)),
    ("ragcli/search/fusion.py", "_load_quality_scores", ("in_clause",)),
}


def _enclosing_function_names(tree):
    names = {}

    def visit(node, current):
        for child in ast.iter_child_nodes(node):
            inner = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else current
            names[child] = inner
            visit(child, inner)

    visit(tree, "<module>")
    return names


def _is_sql_literal(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, str) and bool(_SQL_STATEMENT.match(node.value))


def _dynamic_sql_sites():
    sites = set()
    for path in sorted(PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        owners = _enclosing_function_names(tree)
        relative = path.relative_to(PACKAGE.parent).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.JoinedStr):
                head = "".join(part.value for part in node.values if isinstance(part, ast.Constant))
                holes = tuple(sorted(ast.unparse(part.value) for part in node.values if isinstance(part, ast.FormattedValue)))
                if holes and _SQL_STATEMENT.match(head):
                    sites.add((relative, owners[node], holes))
            elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)) and _is_sql_literal(node.left):
                sites.add((relative, owners[node], (f"<{type(node.op).__name__} on a SQL literal>",)))
            elif (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "format"
                and _is_sql_literal(node.func.value)
            ):
                sites.add((relative, owners[node], ("<str.format on a SQL literal>",)))
    return sites


def test_sql_is_parameterized_except_at_reviewed_sites():
    unreviewed = sorted(_dynamic_sql_sites() - REVIEWED_DYNAMIC_SQL)

    assert not unreviewed, (
        "SQL built by string interpolation/concatenation; pass values as bind variables, or have the "
        f"new site reviewed and add it to REVIEWED_DYNAMIC_SQL: {unreviewed}"
    )


def _ddl_columns():
    tables = {}
    for table, ddl in get_create_schemas_sql({"vector_index": {"dimension": 768}}):
        body = re.sub(r"--[^\n]*", "", ddl)
        body = body[body.index("(") + 1 : body.rindex(")")]
        definitions, depth, current = [], 0, ""
        for char in body:
            depth += (char == "(") - (char == ")")
            if char == "," and depth == 0:
                definitions.append(current)
                current = ""
            else:
                current += char
        definitions.append(current)
        tables[table.upper()] = {
            words[0].lower()
            for words in (definition.split() for definition in definitions)
            if words and words[0].upper() not in {"FOREIGN", "CONSTRAINT", "PRIMARY", "UNIQUE", "CHECK"}
        }
    return tables


_INSERT = re.compile(r"INSERT\s+INTO\s+(\w+)\s*\(([^)]*)\)", re.IGNORECASE)
_UPDATE = re.compile(r"UPDATE\s+(\w+)\s+SET\s+(.*?)(?:\bWHERE\b|$)", re.IGNORECASE | re.DOTALL)


def _statement_texts():
    for path in sorted(PACKAGE.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                yield path, node.lineno, node.value
            elif isinstance(node, ast.JoinedStr):
                yield path, node.lineno, "".join(
                    part.value if isinstance(part, ast.Constant) else "{}" for part in node.values
                )


def test_insert_and_update_columns_exist_in_the_ddl():
    tables = _ddl_columns()
    unknown, checked = [], 0
    for path, line, text in _statement_texts():
        where = f"{path.relative_to(PACKAGE.parent).as_posix()}:{line}"
        for match in _INSERT.finditer(text):
            table, columns = match.group(1), [c.strip().lower() for c in match.group(2).split(",") if c.strip()]
            checked += 1
            unknown += [f"{where} INSERT {table}.{c}" for c in columns if c not in tables.get(table.upper(), ())]
        for match in _UPDATE.finditer(text):
            table, assigned = match.group(1), re.findall(r"(\w+)\s*=", match.group(2))
            checked += 1
            unknown += [f"{where} UPDATE {table}.{c}" for c in assigned if c.lower() not in tables.get(table.upper(), ())]

    assert len(tables) >= 10 and checked >= 10, "the DDL/statement scanner found (almost) nothing to check"
    assert not unknown, f"columns missing from schemas.py: {unknown}"
