"""
Test that the FastAPI app can be imported and all routes are registered correctly.
Doesn't need a DB connection.
"""
import sys
sys.path.insert(0, ".")

# Patch database URL to a dummy so SQLAlchemy doesn't try to connect on import
import os
os.environ["DATABASE_URL"] = "postgresql://test:test@localhost:5432/test_db"
os.environ["SECRET_KEY"] = "test_secret_key_for_ci"

from app.main import app

routes = [f"{r.methods} {r.path}" for r in app.routes if hasattr(r, 'methods')]
print(f"App loaded successfully. {len(routes)} routes registered:")
for r in sorted(routes):
    print(f"  {r}")
