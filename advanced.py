from dataclasses import dataclass
from core import ident, Condition, TYPES

COMPARISONS = ("=", "<>", ">", ">=", "<", "<=")


@dataclass
class Subquery:
    outer_column: str
    table: str
    inner_column: str
    mode: str
    comparison: str = "="
    condition: Condition | None = None
    correlation: tuple | None = None

    def sql(self, columns):
        if self.mode not in ("IN", "NOT IN", "ANY", "ALL", "EXISTS", "NOT EXISTS", "SCALAR"):
            raise ValueError("Неизвестный тип подзапроса")
        if self.comparison not in COMPARISONS:
            raise ValueError("Неизвестное сравнение")
        exists = self.mode in ("EXISTS", "NOT EXISTS")
        if not exists and self.outer_column not in columns:
            raise ValueError("Выберите внешний столбец")
        target = "1" if exists else f"inner_row.{ident(self.inner_column)}"
        sql = f"SELECT {target} FROM {ident(self.table)} AS inner_row"
        where, params = [], []
        if self.condition:
            expression, values = self.condition.sql()
            where.append("inner_row." + expression)
            params.extend(values)
        if self.correlation:
            inner, op, outer = self.correlation
            if outer not in columns or op not in COMPARISONS:
                raise ValueError("Неверное условие корреляции")
            where.append(f"inner_row.{ident(inner)} {op} outer_row.{ident(outer)}")
        if where:
            sql += " WHERE " + " AND ".join(where)
        if exists:
            return f"{self.mode} ({sql})", params
        prefix = f"outer_row.{ident(self.outer_column)}"
        if self.mode in ("IN", "NOT IN"):
            return f"{prefix} {self.mode} ({sql})", params
        if self.mode == "SCALAR":
            return f"{prefix} {self.comparison} ({sql})", params
        return f"{prefix} {self.comparison} {self.mode} ({sql})", params


@dataclass
class Computed:
    alias: str
    kind: str
    column: str = ""
    value: str = ""
    branches: tuple = ()
    fallback: str = ""

    def dependencies(self):
        return {condition.column for condition, _ in self.branches} if self.kind == "CASE" else {self.column}

    def sql(self):
        if self.kind == "CASE":
            if not self.branches:
                raise ValueError("Добавьте хотя бы одно условие WHEN")
            sql, params = ["CASE"], []
            for condition, result in self.branches:
                expression, values = condition.sql()
                sql.append(f"WHEN {expression} THEN %s::text")
                params.extend(values + [result])
            sql.append("ELSE %s::text END")
            params.append(self.fallback)
            return " ".join(sql), params
        if self.kind in ("COALESCE", "NULLIF"):
            return f"{self.kind}({ident(self.column)}, %s)", [self.value]
        raise ValueError("Неизвестная функция")


def type_name(name):
    return 'lab_sql.' + ident(name)


def literal(value):
    if "\x00" in value:
        raise ValueError("Недопустимый символ")
    return "E'" + value.replace("\\", "\\\\").replace("'", "''") + "'"


def enum_sql(name, labels):
    if not labels or len(set(labels)) != len(labels):
        raise ValueError("Добавьте неповторяющиеся значения ENUM")
    return f"CREATE TYPE {type_name(name)} AS ENUM (" + ", ".join(literal(x) for x in labels) + ")"


def composite_sql(name, attributes, types):
    if not attributes or len({n for n, _ in attributes}) != len(attributes):
        raise ValueError("Добавьте неповторяющиеся поля")
    if any(t not in types for _, t in attributes):
        raise ValueError("Недопустимый тип")
    return f"CREATE TYPE {type_name(name)} AS (" + ", ".join(f"{ident(n)} {t}" for n, t in attributes) + ")"
