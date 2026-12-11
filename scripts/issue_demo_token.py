"""Issue a PROTOTYPE-ONLY bearer token for a SYNTHETIC demo user (owner: Abi).

  .\\.venv\\Scripts\\python.exe scripts\\issue_demo_token.py patient_a --ttl 3600
Users: patient_a, patient_b, caregiver_a, trusted_a. Uses THUNAI_AUTH_SECRET
(demo default only in development/test/demo environments).
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.core.auth.demo_users import DEMO_USERS  # noqa: E402
from app.core.auth.tokens import issue_token  # noqa: E402
from app.core.config import load_env_file  # noqa: E402

load_env_file()  # same THUNAI_AUTH_SECRET as the backend if .env sets one (values never printed)

ap = argparse.ArgumentParser()
ap.add_argument("user", choices=sorted(DEMO_USERS))
ap.add_argument("--ttl", type=int, default=3600)
a = ap.parse_args()
u = DEMO_USERS[a.user]
print(issue_token(u["user_id"], u["role"], u["patient_id"], ttl_seconds=a.ttl))
