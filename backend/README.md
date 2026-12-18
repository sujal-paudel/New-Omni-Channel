# Omni Channel Backend

FastAPI backend for the Omni Channel Desk.

## Run

```bash
python -m uvicorn app.main:app --reload --port 8000
```

## Test

```bash
python -m unittest discover -s tests -p "test_*.py"
```

The current monolithic implementation remains in `app/legacy_main.py` for backward compatibility while the modular package structure is populated under `app/api`, `app/modules`, `app/core`, and `app/integrations`.
