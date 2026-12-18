import tkinter as tk
from tkinter import ttk, messagebox
from core import ident, select_sql, Condition, Aggregate, OPS, AGGS, join_source
from reports import CTE, with_sql, make_view_sql


class ReportsGUI:
    def grouping_dialog(self):
        if not self.columns:
            raise ValueError("Выберите источник.")
        win = tk.Toplevel(self)
        win.title("Расширенная группировка")
        win.grab_set()
        body = ttk.Frame(win, padding=10)
        body.pack(fill="both", expand=True)
        mode = tk.StringVar(value=self.grouping_mode)
        field = tk.StringVar(value=self.columns[0])
        ttk.Label(body, text="Режим").grid(row=0, column=0, sticky="w")
        ttk.Combobox(body, textvariable=mode, values=["GROUP BY", "ROLLUP", "CUBE", "GROUPING SETS"],
                     state="readonly").grid(row=0, column=1, sticky="ew")
        ttk.Label(body, text="Поле группировки").grid(row=1, column=0, sticky="w")
        ttk.Combobox(body, textvariable=field, values=self.columns, state="readonly").grid(row=1, column=1, sticky="ew")
        fields = list(self.grouping_fields or self.selected_values(self.group))
        sets = list(self.grouping_sets)
        fieldbox = tk.Listbox(body, height=6, exportselection=False)
        setbox = tk.Listbox(body, height=6, exportselection=False)
        fieldbox.grid(row=3, column=0, sticky="ew")
        setbox.grid(row=3, column=1, sticky="ew")
        ttk.Label(body, text="Поля (в порядке добавления)").grid(row=2, column=0)
        ttk.Label(body, text="Наборы GROUPING SETS").grid(row=2, column=1)
        def display():
            fieldbox.delete(0, "end")
            setbox.delete(0, "end")
            for f in fields:
                fieldbox.insert("end", f)
            for group in sets:
                setbox.insert("end", "(" + ", ".join(group) + ")")
        def add_field():
            if field.get() not in fields:
                fields.append(field.get())
                display()
        def drop_field():
            for i in reversed(fieldbox.curselection()):
                fields.pop(i)
            display()
        def add_set():
            group = tuple(fields)
            if group not in sets:
                sets.append(group)
                display()
        def total_set():
            if () not in sets:
                sets.append(())
                display()
        def drop_set():
            for i in reversed(setbox.curselection()):
                sets.pop(i)
            display()
        ttk.Button(body, text="Добавить поле", command=add_field).grid(row=4, column=0, sticky="ew")
        ttk.Button(body, text="Добавить набор из полей", command=add_set).grid(row=4, column=1, sticky="ew")
        ttk.Button(body, text="Убрать выбранное поле", command=drop_field).grid(row=5, column=0, sticky="ew")
        ttk.Button(body, text="Добавить общий итог ()", command=total_set).grid(row=5, column=1, sticky="ew")
        ttk.Button(body, text="Очистить поля", command=lambda: (fields.clear(), display())).grid(row=6, column=0, sticky="ew")
        ttk.Button(body, text="Убрать выбранный набор", command=drop_set).grid(row=6, column=1, sticky="ew")
        def save():
            if mode.get() == "GROUPING SETS" and not sets:
                messagebox.showerror("Ошибка", "Добавьте набор.", parent=win)
                return
            if mode.get() in ("ROLLUP", "CUBE") and not fields:
                messagebox.showerror("Ошибка", "Добавьте поля.", parent=win)
                return
            self.grouping_mode = mode.get()
            self.grouping_fields = fields[:]
            self.grouping_sets = sets[:]
            active = list(dict.fromkeys(c for group in sets for c in group)) if mode.get() == "GROUPING SETS" else fields
            self.group.selection_clear(0, "end")
            if mode.get() != "GROUP BY" or active:
                self.selected.selection_clear(0, "end")
            for i, col in enumerate(self.columns):
                if col in active:
                    self.group.selection_set(i)
                    self.selected.selection_set(i)
            self.grouping_label.set(mode.get())
            self.update_order()
            win.destroy()
        ttk.Button(body, text="Применить", command=save).grid(row=7, column=1, sticky="e", pady=6)
        display()

    def grouping_reset(self):
        self.grouping_mode = "GROUP BY"
        self.grouping_fields = []
        self.grouping_sets = []
        self.grouping_label.set("GROUP BY")

    def build_views(self):
        bar = ttk.Frame(self.views_tab)
        bar.pack(fill="x", pady=5)
        for label, fn in (
            ("Создать VIEW", lambda: self.create_view("VIEW")),
            ("Создать MATERIALIZED VIEW", lambda: self.create_view("MATERIALIZED VIEW")),
            ("Изменить определение", self.replace_view),
            ("REFRESH / данные", self.refresh_view),
            ("Переименовать", self.rename_view),
            ("Удалить", self.drop_view),
        ):
            ttk.Button(bar, text=label, command=lambda f=fn: self.safe(f)).pack(side="left", padx=3)
        panel = ttk.Panedwindow(self.views_tab, orient="horizontal")
        panel.pack(fill="both", expand=True)
        left, right = ttk.Frame(panel), ttk.Frame(panel)
        panel.add(left, weight=1)
        panel.add(right, weight=3)
        frame, self.views_tree, self.views_pop = self.table_view(left)
        frame.pack(fill="both", expand=True)
        self.views_tree.bind("<<TreeviewSelect>>", lambda e: self.safe(self.inspect_view) if self.views_tree.selection() else None)
        ttk.Button(left, text="Обновить список", command=lambda: self.safe(self.refresh_views)).pack(fill="x")
        ttk.Label(right, text="Структура").pack(anchor="w")
        frame, _, self.view_fields_pop = self.table_view(right)
        frame.pack(fill="both", expand=True)
        ttk.Label(right, text="Данные").pack(anchor="w")
        frame, _, self.view_data_pop = self.table_view(right)
        frame.pack(fill="both", expand=True)
        self.view_text = tk.Text(right, height=5, wrap="word", state="disabled")
        self.view_text.pack(fill="x")

    def refresh_views(self):
        self.require()
        self.views_pop(["Имя", "Тип"], self.db.views())
        self.view_fields_pop([], [])
        self.view_data_pop([], [])
        self.write_text(self.view_text, "")

    def chosen_view(self):
        self.require()
        if not self.views_tree.selection():
            raise ValueError("Выберите представление.")
        return self.views_tree.item(self.views_tree.selection()[0], "values")

    def write_text(self, widget, text):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def inspect_view(self):
        name, kind = self.chosen_view()
        self.view_fields_pop(["Столбец", "Тип"], self.db.view_fields(name))
        self.write_text(self.view_text, self.db.view_definition(name))
        self.view_data_pop([], [])
        cols, rows = self.db.run(f"SELECT * FROM {ident(name)}")
        self.view_data_pop(cols, rows)

    def create_view(self, kind):
        self.require()
        query, params = self.current_query()
        def save(v):
            self.db.run(make_view_sql(v["name"], kind, query), params, ddl=True)
            self.refresh_views()
        self.form("Создать " + kind + " из текущего SELECT", [("name", "Имя представления", "")], save)

    def replace_view(self):
        name, kind = self.chosen_view()
        if kind != "VIEW":
            raise ValueError("Для материализованного представления используйте REFRESH.")
        query, params = self.current_query()
        if messagebox.askyesno("Изменить VIEW", "Заменить определение текущей выборкой SELECT?", parent=self):
            self.db.run(make_view_sql(name, kind, query, replace=True), params, ddl=True)
            self.inspect_view()

    def refresh_view(self):
        name, kind = self.chosen_view()
        if kind == "MATERIALIZED VIEW":
            self.db.run(f"REFRESH MATERIALIZED VIEW {ident(name)}")
        self.inspect_view()

    def rename_view(self):
        name, kind = self.chosen_view()
        def save(v):
            self.db.run(f"ALTER {kind} {ident(name)} RENAME TO {ident(v['name'])}")
            self.refresh_views()
        self.form("Переименовать", [("name", "Новое имя", name)], save)

    def drop_view(self):
        name, kind = self.chosen_view()
        if messagebox.askyesno("Удалить", f"Удалить {kind} {name}?", parent=self):
            self.db.run(f"DROP {kind} {ident(name)} RESTRICT")
            self.refresh_views()

    def build_cte(self):
        self.ctes = []
        bar = ttk.Frame(self.cte_tab)
        bar.pack(fill="x", pady=6)
        for label, fn in (
            ("Добавить CTE", lambda: self.cte_form(False)),
            ("CTE из текущего SELECT", self.capture_cte),
            ("Удалить последний", self.remove_cte),
            ("Очистить", self.clear_cte),
            ("Итоговый SELECT", lambda: self.cte_form(True)),
        ):
            ttk.Button(bar, text=label, command=lambda f=fn: self.safe(f)).pack(side="left", padx=4)
        frame, _, self.cte_blocks_pop = self.table_view(self.cte_tab)
        frame.pack(fill="both", expand=True)
        ttk.Label(self.cte_tab, text="Результат WITH").pack(anchor="w")
        frame, _, self.cte_result_pop = self.table_view(self.cte_tab)
        frame.pack(fill="both", expand=True)
        self.cte_text = tk.Text(self.cte_tab, height=5, wrap="word", state="disabled")
        self.cte_text.pack(fill="x")

    def update_cte_list(self):
        self.cte_blocks_pop(["Имя CTE", "Столбцы", "SELECT"], [
            (b.name, ", ".join(b.columns), b.sql) for b in self.ctes])

    def clear_cte(self):
        self.ctes.clear()
        self.update_cte_list()
        self.cte_result_pop([], [])
        self.write_text(self.cte_text, "")

    def remove_cte(self):
        if self.ctes:
            self.ctes.pop()
            self.update_cte_list()
            self.cte_result_pop([], [])
            self.write_text(self.cte_text, "")

    def relation_columns(self):
        result = {t: [r[0] for r in self.db.columns(t)] for t in self.db.tables()}
        result.update({name: [r[0] for r in self.db.view_fields(name)] for name, _ in self.db.views()})
        result.update({b.name: b.columns for b in self.ctes})
        return result

    def add_cte_block(self, name, query, params, columns):
        ident(name)
        if name in self.relation_columns():
            raise ValueError("Это имя уже используется.")
        self.ctes.append(CTE(name, query, list(params), columns))
        self.update_cte_list()

    def capture_cte(self):
        self.require()
        query, params = self.current_query()
        cols = self.selected_values(self.selected) + [a.alias for a in self.aggregates + self.computed]
        self.form("CTE из текущего SELECT", [("name", "Имя CTE", "")],
                  lambda v: self.add_cte_block(v["name"], query, params, cols))

    def cte_form(self, final):
        self.require()
        relations = self.relation_columns()
        if not relations or (final and not self.ctes):
            raise ValueError("Создайте таблицу и хотя бы один CTE для итоговой выборки.")
        win = tk.Toplevel(self)
        win.title("Итоговый SELECT" if final else "Новый блок CTE")
        win.grab_set()
        body = ttk.Frame(win, padding=10)
        body.pack(fill="both", expand=True)
        entries = {}
        def field(key, label, values=None, default=""):
            index = len(entries)
            var = tk.StringVar(value=default)
            widget = ttk.Entry(body, textvariable=var, width=30) if values is None else ttk.Combobox(
                body, textvariable=var, values=values, state="readonly", width=28)
            ttk.Label(body, text=label).grid(row=index, column=0, sticky="w", pady=2)
            widget.grid(row=index, column=1, padx=6, sticky="ew")
            entries[key] = (var, widget)
            return widget
        if not final:
            field("name", "Имя CTE")
        names = list(relations)
        first = self.ctes[-1].name if self.ctes else names[0]
        source_box = field("source", "FROM", names, first)
        join_box = field("join", "JOIN (необязательно)", [""]+names)
        field("kind", "Тип JOIN", ["INNER", "LEFT", "RIGHT", "FULL"], "INNER")
        field("left", "Поле слева", [])
        field("right", "Поле справа", [])
        field("filter_col", "WHERE: столбец", [])
        field("filter_op", "Оператор", OPS, "=")
        field("filter_value", "Значение")
        field("agg", "Агрегат", [""]+list(AGGS))
        field("agg_col", "Поле агрегата", [])
        field("agg_alias", "Имя агрегата", "total")
        field("order", "ORDER BY", [])
        field("direction", "Направление", ["ASC", "DESC"], "ASC")
        r = len(entries)
        ttk.Label(body, text="Столбцы SELECT").grid(row=r, column=0)
        ttk.Label(body, text="GROUP BY").grid(row=r, column=1)
        selected = tk.Listbox(body, selectmode="multiple", exportselection=False, height=6)
        groups = tk.Listbox(body, selectmode="multiple", exportselection=False, height=6)
        selected.grid(row=r+1, column=0, sticky="ew")
        groups.grid(row=r+1, column=1, sticky="ew")
        def val(key):
            return entries[key][0].get()
        def choices(key, values, default=None):
            var, widget = entries[key]
            widget.configure(values=values)
            var.set(default if default is not None else (values[0] if values else ""))
        def refresh(event=None):
            left = relations[val("source")]
            right = relations[val("join")] if val("join") else []
            choices("left", left)
            choices("right", right)
            columns = ["a_"+x for x in left]+["b_"+x for x in right] if right else left
            choices("filter_col", [""]+columns)
            choices("agg_col", ["*"]+columns)
            choices("order", [""]+columns+[val("agg_alias")])
            for box in (selected, groups):
                box.delete(0, "end")
                for col in columns:
                    box.insert("end", col)
            selected.selection_set(0, "end")
        source_box.bind("<<ComboboxSelected>>", refresh)
        join_box.bind("<<ComboboxSelected>>", refresh)
        refresh()
        def execute():
            try:
                source, cols = ident(val("source")), relations[val("source")]
                if val("join"):
                    source, cols = join_source(val("source"), val("join"), val("left"), val("right"),
                                               val("kind"), cols, relations[val("join")])
                fields = [selected.get(i) for i in selected.curselection()]
                group = [groups.get(i) for i in groups.curselection()]
                aggs = [Aggregate(val("agg"), val("agg_col"), val("agg_alias"))] if val("agg") else []
                filters = [Condition(val("filter_col"), val("filter_op"), val("filter_value"))] if val("filter_col") else []
                sql, params = select_sql(source, cols, fields, filters, group, aggs,
                                         order=val("order") or None, descending=val("direction")=="DESC")
                if final:
                    sql, params = with_sql(self.ctes, sql, params)
                    result_cols, rows = self.db.run(sql, params)
                    self.cte_result_pop(result_cols, rows)
                    self.write_text(self.cte_text, sql + ("\nПараметры: " + repr(params) if params else ""))
                else:
                    self.add_cte_block(val("name"), sql, params, fields + [a.alias for a in aggs])
                win.destroy()
            except Exception as exc:
                messagebox.showerror("Ошибка", str(exc), parent=win)
        ttk.Button(body, text="Выполнить" if final else "Добавить блок", command=execute).grid(row=r+2, column=1, sticky="e", pady=6)
