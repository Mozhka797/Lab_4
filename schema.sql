CREATE SCHEMA IF NOT EXISTS lab_sql;
CREATE TABLE IF NOT EXISTS lab_sql.departments (
    id integer PRIMARY KEY,
    name text NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS lab_sql.employees (
    id integer PRIMARY KEY,
    name text NOT NULL,
    salary numeric(12,2) CHECK (salary >= 0),
    department_id integer REFERENCES lab_sql.departments(id)
);
INSERT INTO lab_sql.departments (id, name) VALUES
    (1, 'Разработка'), (2, 'Дизайн'), (3, 'Поддержка'), (4, 'Маркетинг')
ON CONFLICT DO NOTHING;
INSERT INTO lab_sql.employees (id, name, salary, department_id) VALUES
    (1, 'Анна', 95000, 1), (2, 'Иван', 80000, 1),
    (3, 'Мария', 72000, 2), (4, 'Олег', 65000, 3),
    (5, 'Елена', 88000, 2), (6, 'Павел', 61000, NULL)
ON CONFLICT DO NOTHING;
