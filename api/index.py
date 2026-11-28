# Vercel serverless entrypoint. All routes are rewritten here by vercel.json.
from app.main import app  # noqa: F401
