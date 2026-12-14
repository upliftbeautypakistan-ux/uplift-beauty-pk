"""Production entry point.

Run with:  gunicorn wsgi:app --preload --workers 2 --bind 0.0.0.0:$PORT
(--preload runs the database setup below once, before the workers start)
"""
import os

from app import app, init_database

# Create missing tables/columns and the first admin (from ADMIN_EMAIL / ADMIN_PASSWORD) if needed
try:
    init_database()
except Exception as setup_error:  # never stop the site from starting because of setup
    app.logger.error(f"Database setup failed: {setup_error}")

# Optional: load the demo catalogue (safe to repeat; never overwrites admin changes)
if os.environ.get('SEED_DEMO_DATA') == '1':
    try:
        import seed_demo_data
        seed_demo_data.run()
    except Exception as seed_error:
        app.logger.error(f"Demo data failed: {seed_error}")

if __name__ == '__main__':
    app.run()
