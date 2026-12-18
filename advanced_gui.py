import tkinter as tk
from tkinter import ttk, messagebox
from advanced import Subquery, Computed, COMPARISONS, type_name, enum_sql, composite_sql, literal
from core import TYPES, OPS, Condition, ident


class AdvancedGUI:
    def type_options(self):
        return list(TYPES) + [type_name(row[0]) for row in self.db.user_types()]

    def build_types(self):
        bar = ttk.Frame(self.types_tab)
        bar.pack(fill="x", pady=6)
        for label, fn in (
            ("Создать ENUM", lambda: self.create_type("ENUM")),
            ("Создать составной тип", lambda: self.create_type("COMPOSITE")),
            ("Переименовать", self.rename_type),
            ("Изменить тип", self.edit_type),
            ("Удалить", self.drop_type),
            ("Обновить", self.refresh_types),
        ):
            ttk.Button(bar, text=label, command=lambda f=fn: self.safe(f)).pack(side="left", padx=3)
        frame, self.types_tree, self.types_pop = self.table_view(self.types_tab)
        frame.pack(fill="both", expand=True)

    def refresh_types(self):
        self.require()
        self.types_pop(["Имя", "Вид", "Значения / поля"], self.db.user_types())

    def chosen_type(self):
        self.require()
        selected = self.types_tree.selection()
        if not selected:
            raise ValueError("Выберите тип")
        return self.types_tree.item(selected[0], "values")[:2]

    def create_type(self, kind):
        self.require()
        options = self.type_options()
        win = tk.Toplevel(self)
        win.title("Новый тип " + kind)
        win.transient(self)
        win.grab_set()
        body = ttk.Frame(win, padding=12)
        body.pack(fill="both", expand=True)
        name, value = tk.StringVar(), tk.StringVar()
        fieldtype = tk.StringVar(value=options[0])
        ttk.Label(body, text="Имя типа").grid(row=0, column=0, sticky="w")
        ttk.Entry(body, textvariable=name).grid(row=0, column=1, sticky="ew")
        ttk.Label(body, text="Значение ENUM" if kind == "ENUM" else "Имя поля").grid(row=1, column=0, sticky="w")
        ttk.Entry(body, textvariable=value).grid(row=1, column=1, sticky="ew")
        if kind == "COMPOSITE":
            ttk.Label(body, text="Тип поля").grid(row=2, column=0, sticky="w")
            ttk.Combobox(body, textvariable=fieldtype, values=options, state="readonly").grid(row=2, column=1)
        items = []
        box = tk.Listbox(body, height=7, width=48)
        box.grid(row=4, column=0, columnspan=2, sticky="ew", pady=6)
        def add():
            v = value.get()
            if not v:
                raise ValueError("Введите значение или имя поля")
            item = v if kind == "ENUM" else (v, fieldtype.get())
            if kind == "COMPOSITE":
                ident(v)
            items.append(item)
            box.insert("end", v if kind == "ENUM" else f"{v}  {fieldtype.get()}")
            value.set("")
        def remove():
            for i in reversed(box.curselection()):
                items.pop(i)
                box.delete(i)
        ttk.Button(body, text="Добавить", command=lambda: self.safe(add)).grid(row=3, column=0, sticky="ew")
        ttk.Button(body, text="Убрать выбранное", command=remove).grid(row=3, column=1, sticky="ew")
        def save():
            try:
                sql = enum_sql(name.get(), items) if kind == "ENUM" else composite_sql(name.get(), items, options)
                self.db.run(sql)
                self.refresh_types()
                win.destroy()
            except Exception as exc:
                messagebox.showerror("Ошибка", str(exc), parent=win)
        ttk.Button(body, text="Создать тип", command=save).grid(row=5, column=1, sticky="e")

    def rename_type(self):
        name, _ = self.chosen_type()
        def save(v):
            self.db.run(f"ALTER TYPE {type_name(name)} RENAME TO {ident(v['name'])}")
            self.refresh_types()
            self.refresh_schema()
        self.form("Переименовать тип", [("name", "Новое имя", name)], save)

    def drop_type(self):
        name, _ = self.chosen_type()
        if messagebox.askyesno("Удалить тип", f"Удалить тип {name}?", parent=self):
            self.db.run(f"DROP TYPE {type_name(name)} RESTRICT")
            self.refresh_types()

    def edit_type(self):
        name, kind = self.chosen_type()
        target = type_name(name)
        if kind == "ENUM":
            _, rows = self.db.run("""
                SELECT e.enumlabel FROM pg_enum e JOIN pg_type t ON t.oid=e.enumtypid
                JOIN pg_namespace n ON n.oid=t.typnamespace
                WHERE n.nspname='lab_sql' AND t.typname=%s ORDER BY e.enumsortorder
            """, [name])
            def save(v):
                if not v["value"]:
                    raise ValueError("Введите новое значение")
                if v["old"]:
                    sql = f"ALTER TYPE {target} RENAME VALUE {literal(v['old'])} TO {literal(v['value'])}"
                else:
                    sql = f"ALTER TYPE {target} ADD VALUE {literal(v['value'])}"
                self.db.run(sql)
                self.refresh_types()
            self.form("Изменить ENUM", [("old", "Старое значение (пусто — добавить)", [""]+[r[0] for r in rows]),
                                         ("value", "Новое значение", "")], save)
        else:
            _, rows = self.db.run("""
                SELECT a.attname FROM pg_attribute a JOIN pg_type t ON t.typrelid=a.attrelid
                JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname='lab_sql'
                AND t.typname=%s AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum
            """, [name])
            def save(v):
                action = v["action"]
                if action == "Добавить":
                    sql = f"ALTER TYPE {target} ADD ATTRIBUTE {ident(v['new'])} {v['type']}"
                elif action == "Удалить":
                    sql = f"ALTER TYPE {target} DROP ATTRIBUTE {ident(v['old'])} RESTRICT"
                elif action == "Переименовать":
                    sql = f"ALTER TYPE {target} RENAME ATTRIBUTE {ident(v['old'])} TO {ident(v['new'])}"
                else:
                    sql = f"ALTER TYPE {target} ALTER ATTRIBUTE {ident(v['old'])} TYPE {v['type']}"
                self.db.run(sql)
                self.refresh_types()
            self.form("Изменить составной тип", [
                ("action", "Действие", ["Добавить", "Удалить", "Переименовать", "Изменить тип"]),
                ("old", "Существующее поле", [""]+[r[0] for r in rows]),
                ("new", "Новое имя поля", ""), ("type", "Тип поля", self.type_options())], save)

    def output_window(self):
        self.require()
        if not self.source:
            raise ValueError("Выберите таблицу")
        if self.output and self.output.winfo_exists():
            self.output.lift()
            return
        win = self.output = tk.Toplevel(self)
        win.title("Результат SELECT")
        win.geometry("1000x660")
        bar = ttk.Frame(win, padding=8)
        bar.pack(fill="x")
        for label, fn in (
            ("Подзапрос", self.add_subquery), ("CASE", self.add_case),
            ("COALESCE / NULLIF", self.add_null),
            ("Сброс выражений", self.clear_computed), ("WHERE", self.add_filter),
            ("Выполнить SELECT", self.preview),
        ):
            ttk.Button(bar, text=label, command=lambda f=fn: self.safe(f)).pack(side="left", padx=3)
        settings = ttk.Frame(win, padding=(8, 0, 8, 4))
        settings.pack(fill="x")
        for label, fn in (
            ("Столбцы / GROUP BY", self.output_group),
            ("Агрегат", self.add_aggregate), ("Сброс агрегатов", self.clear_aggregates),
            ("HAVING", self.set_having), ("Сброс HAVING", self.clear_having),
            ("ORDER BY", self.output_order),
            ("ROLLUP / CUBE / SETS", self.grouping_dialog),
        ):
            ttk.Button(settings, text=label, command=lambda f=fn: self.safe(f)).pack(side="left", padx=3)
        ttk.Label(win, textvariable=self.source_label).pack(anchor="w", padx=8)
        panel = ttk.Frame(win, padding=8)
        panel.pack(fill="x")
        ttk.Label(panel, text="Подзапросы (AND)").pack(anchor="w")
        self.sub_list = tk.Listbox(panel, height=4, exportselection=False)
        self.sub_list.pack(fill="x")
        ttk.Button(panel, text="Убрать выбранный", command=self.remove_subquery).pack(anchor="w", pady=4)
        ttk.Label(panel, textvariable=self.computed_label, wraplength=900).pack(anchor="w")
        frame, _, self.output_pop = self.table_view(win)
        frame.pack(fill="both", expand=True, padx=8)
        self.output_sql = tk.Text(win, height=5, wrap="word", state="disabled")
        self.output_sql.pack(fill="x", padx=8, pady=8)
        self.sync_subqueries()
        self.preview()

    def output_group(self):
        win = tk.Toplevel(self.output)
        win.title("SELECT / GROUP BY")
        win.grab_set()
        body = ttk.Frame(win, padding=10)
        body.pack(fill="both", expand=True)
        boxes = []
        for i, (title, old) in enumerate((("SELECT", self.selected), ("GROUP BY", self.group))):
            ttk.Label(body, text=title).grid(row=0, column=i)
            box = tk.Listbox(body, selectmode="multiple", exportselection=False, height=10)
            box.grid(row=1, column=i, padx=4)
            for col in self.columns:
                box.insert("end", col)
            for index in old.curselection():
                box.selection_set(index)
            boxes.append((box, old))
        def save():
            self.grouping_reset()
            for new, old in boxes:
                old.selection_clear(0, "end")
                for index in new.curselection():
                    old.selection_set(index)
            self.update_order()
            win.destroy()
        ttk.Button(body, text="Применить", command=save).grid(row=2, column=1, pady=6)

    def output_order(self):
        self.update_order()
        def save(v):
            self.order_var.set(v["column"])
            self.direction.set(v["direction"])
        self.form("ORDER BY", [
            ("column", "Столбец", list(self.order_box["values"])),
            ("direction", "Направление", ["ASC", "DESC"])], save)

    def sync_subqueries(self):
        if self.output and self.output.winfo_exists():
            self.sub_list.delete(0, "end")
            for s in self.subqueries:
                sql, _ = s.sql(self.columns)
                self.sub_list.insert("end", sql)

    def remove_subquery(self):
        for i in reversed(self.sub_list.curselection()):
            del self.subqueries[i]
        self.sync_subqueries()

    def add_subquery(self):
        if not self.columns or not self.tables:
            raise ValueError("Выберите источник")
        win = tk.Toplevel(self.output if self.output and self.output.winfo_exists() else self)
        win.title("Конструктор подзапроса")
        win.grab_set()
        body = ttk.Frame(win, padding=10)
        body.pack(fill="both", expand=True)
        fields = {}
        def field(key, label, values=None, default=""):
            i = len(fields)
            var = tk.StringVar(value=default)
            widget = ttk.Entry(body, textvariable=var, width=30) if values is None else ttk.Combobox(
                body, textvariable=var, values=values, state="readonly", width=28)
            ttk.Label(body, text=label).grid(row=i, column=0, sticky="w", pady=3)
            widget.grid(row=i, column=1, sticky="ew", padx=6)
            fields[key] = (var, widget)
            return widget
        field("mode", "Тип", ["IN", "NOT IN", "ANY", "ALL", "EXISTS", "NOT EXISTS", "SCALAR"], "IN")
        field("outer", "Внешний столбец", self.columns, self.columns[0])
        field("cmp", "Сравнение (ANY / ALL / SCALAR)", COMPARISONS, "=")
        tablebox = field("table", "Внутренняя таблица", self.tables, self.tables[0])
        field("inner", "Внутренний SELECT", [])
        field("filter_col", "Фильтр внутри SELECT", [])
        field("filter_op", "Оператор фильтра", OPS, "=")
        field("filter_value", "Значение", None, "")
        field("corr_inner", "Поле корреляции внутри", [])
        field("corr_op", "Сравнение полей", COMPARISONS, "=")
        field("corr_outer", "Поле корреляции снаружи", [""]+self.columns)
        def refresh(event=None):
            cols = [r[0] for r in self.db.columns(fields["table"][0].get())]
            for key in ("inner", "filter_col", "corr_inner"):
                var, widget = fields[key]
                widget.configure(values=cols if key == "inner" else [""]+cols)
                var.set(cols[0] if key == "inner" and cols else "")
        tablebox.bind("<<ComboboxSelected>>", lambda e: self.safe(refresh))
        refresh()
        def save():
            try:
                v = {k: item[0].get() for k, item in fields.items()}
                condition = Condition(v["filter_col"], v["filter_op"], v["filter_value"]) if v["filter_col"] else None
                if bool(v["corr_inner"]) != bool(v["corr_outer"]):
                    raise ValueError("Для корреляции выберите оба поля")
                correlation = (v["corr_inner"], v["corr_op"], v["corr_outer"]) if v["corr_inner"] else None
                sub = Subquery(v["outer"], v["table"], v["inner"], v["mode"], v["cmp"], condition, correlation)
                sub.sql(self.columns)
                self.subqueries.append(sub)
                self.sync_subqueries()
                win.destroy()
            except Exception as exc:
                messagebox.showerror("Ошибка", str(exc), parent=win)
        ttk.Button(body, text="Добавить подзапрос", command=save).grid(row=len(fields), column=1, sticky="e", pady=8)

    def add_computed(self, expr):
        ident(expr.alias)
        if expr.alias in self.columns or expr.alias in [e.alias for e in self.computed + self.aggregates]:
            raise ValueError("Псевдоним уже занят")
        expr.sql()
        self.computed.append(expr)
        self.computed_label.set("Вычисляемые поля: " + ", ".join(e.alias + " (" + e.kind + ")" for e in self.computed))
        self.update_order()

    def clear_computed(self):
        self.computed = []
        self.computed_label.set("")
        self.update_order()

    def add_null(self):
        if not self.columns:
            raise ValueError("Выберите источник")
        self.form("COALESCE / NULLIF", [
            ("kind", "Функция", ["COALESCE", "NULLIF"]), ("col", "Столбец", self.columns),
            ("value", "Подстановка / сравнение", ""), ("alias", "Имя результата", "null_result")],
            lambda v: self.add_computed(Computed(v["alias"], v["kind"], v["col"], v["value"])))

    def add_case(self):
        if not self.columns:
            raise ValueError("Выберите источник")
        win = tk.Toplevel(self)
        win.title("Конструктор CASE")
        win.grab_set()
        body = ttk.Frame(win, padding=10)
        body.pack(fill="both", expand=True)
        col, op = tk.StringVar(value=self.columns[0]), tk.StringVar(value="=")
        value, then, fallback, alias = tk.StringVar(), tk.StringVar(), tk.StringVar(), tk.StringVar(value="case_result")
        entries = [
            ("WHEN: столбец", ttk.Combobox(body, textvariable=col, values=self.columns, state="readonly")),
            ("Оператор", ttk.Combobox(body, textvariable=op, values=OPS, state="readonly")),
            ("Значение WHEN", ttk.Entry(body, textvariable=value)),
            ("THEN: текст", ttk.Entry(body, textvariable=then)),
            ("ELSE: текст", ttk.Entry(body, textvariable=fallback)),
            ("Имя результата", ttk.Entry(body, textvariable=alias)),
        ]
        for i, (label, widget) in enumerate(entries):
            ttk.Label(body, text=label).grid(row=i, column=0, sticky="w", pady=3)
            widget.grid(row=i, column=1, sticky="ew", padx=6)
        branches = []
        box = tk.Listbox(body, height=5, width=50)
        box.grid(row=7, column=0, columnspan=2, sticky="ew")
        def add():
            cond = Condition(col.get(), op.get(), value.get())
            branches.append((cond, then.get()))
            box.insert("end", f"WHEN {cond.column} {cond.op} {cond.value} THEN {then.get()}")
        def remove():
            for i in reversed(box.curselection()):
                branches.pop(i)
                box.delete(i)
        ttk.Button(body, text="Добавить WHEN", command=add).grid(row=6, column=0)
        ttk.Button(body, text="Убрать WHEN", command=remove).grid(row=6, column=1)
        def save():
            try:
                self.add_computed(Computed(alias.get(), "CASE", branches=tuple(branches), fallback=fallback.get()))
                win.destroy()
            except Exception as exc:
                messagebox.showerror("Ошибка", str(exc), parent=win)
        ttk.Button(body, text="Добавить CASE", command=save).grid(row=8, column=1, sticky="e", pady=6)
