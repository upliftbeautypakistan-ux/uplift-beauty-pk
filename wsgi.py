"""Production entry point.

Run with:  gunicorn wsgi:app --preload --workers 2 --bind 0.0.0.0:$PORT
(--preload runs the database setup below once, before the workers start)
"""
from app import app, init_database

# Create missing tables/columns and the first admin (from ADMIN_EMAIL / ADMIN_PASSWORD) if needed
try:
    init_database()
except Exception as setup_error:  # never stop the site from starting because of setup
    app.logger.error(f"Database setup failed: {setup_error}")

if __name__ == '__main__':
    app.run()
