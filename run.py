import logging
from routes import app, socketio, db

# --- FIX: Create database tables here ---
# This ensures the app is fully initialized before any database operations.

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    # The logger is already configured in routes.py, so we can just get it.
    logger = logging.getLogger(__name__)
    
    logger.info("[SYSTEM] Starting Styx Feature-Space Application...")
    logger.info("[SYSTEM] Server ready - navigate to http://127.0.0.1:5000")
    
    # Use allow_unsafe_werkzeug only for development.
    # For production, use a proper WSGI server like Gunicorn or Waitress.
    socketio.run(
        app,
        port=5000,
        host='127.0.0.1',
        debug=app.config['DEBUG'],
        allow_unsafe_werkzeug=True 
    )

# Note: In production, consider using a WSGI server and remove allow_unsafe_werkzeug.