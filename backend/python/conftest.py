import os

# Provide a test-only secret before application settings are imported.
os.environ.setdefault("JWT_SECRET", "test-only-secret-do-not-use-in-production-123456")
