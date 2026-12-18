# Лабораторная работа №4

Графический интерфейс для работы с PostgreSQL на Python (Tkinter).

## Запуск

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Для работы необходим PostgreSQL. В приложении укажите параметры подключения и при необходимости создайте демонстрационные таблицы.

## Тестирование

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```
