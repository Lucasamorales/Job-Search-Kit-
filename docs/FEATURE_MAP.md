# Feature map

How to reach each user-visible feature, and how it is checked. Paths are dashboard routes
(`python -m app`, or `python -m app --demo` for made-up sample data).

| Feature | Path to follow | Code | Tests | Screenshot (scripts/drive.py) |
|---|---|---|---|---|
| App shell, health, errors | Open `/`; `/health` returns `{"status": "ok"}`; an unknown page shows the friendly 404 | `app/server.py`, `app/settings.py`, `app/logs.py` | `app/tests/test_foundation.py`, smoke `app/tests/test_smoke.py` | `artifacts/home.png` |
