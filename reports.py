from dataclasses import dataclass
from core import ident


@dataclass
class CTE:
    name: str
    sql: str
    params: list
    columns: list


def with_sql(blocks, statement, params=()):
    if not blocks:
        raise ValueError("Добавьте хотя бы один CTE.")
    if len({b.name for b in blocks}) != len(blocks):
        raise ValueError("Имена CTE должны быть уникальными.")
    parts = [f"{ident(b.name)} AS ({b.sql})" for b in blocks]
    values = [value for b in blocks for value in b.params]
    values.extend(params)
    return "WITH " + ", ".join(parts) + " " + statement, values


def make_view_sql(name, kind, query, replace=False):
    if kind not in ("VIEW", "MATERIALIZED VIEW"):
        raise ValueError("Неизвестный вид представления.")
    if replace and kind != "VIEW":
        raise ValueError("Для материализованного представления используйте REFRESH.")
    return f"CREATE {'OR REPLACE ' if replace else ''}{kind} {ident(name)} AS {query}"
