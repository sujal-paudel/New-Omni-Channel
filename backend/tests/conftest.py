import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("RUSHDB_API_KEY", "")
os.environ.setdefault("RUSHDB_ENGINE_URL", "")
