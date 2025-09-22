import os, json
import logging
import firebase_admin
from firebase_admin import credentials, firestore
from flask import Flask, render_template, request, redirect, url_for, jsonify, session, send_from_directory, flash, Response, stream_with_context
from flask_socketio import SocketIO, emit
from werkzeug.utils import secure_filename
from datetime import datetime
from functools import wraps
from dotenv import load_dotenv
import time
import psutil
import threading
from threading import Thread

# --- Local Imports ---
from config import get_config
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
import system_services
from modules.image_poisoning.poison_pipeline import run_poison_pipeline
from modules.image_poisoning.watermarker import extract_watermark
from firebase_auth import firebase_auth

# Import optimized feature-space modules
from modules.feature_extractor import FeatureExtractor
from modules.request_generator import ResponsePoisoner
from modules.optimization_manager import OptimizationManager
#from modules.forensics_analyzer import ForensicsAnalyzer

load_dotenv()

# --- App Initialization ---
config_class = get_config()

app = Flask(__name__)
app.config.from_object(config_class)

# --- Initialize app with config logic ---
config_class.init_app(app)

# Initialize extensions AFTER the app is configured
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///users.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
socketio = SocketIO(app, async_mode='threading')
thread = None

# --- Logging Setup ---
logging.basicConfig(
    level=getattr(logging, app.config['LOG_LEVEL']),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(app.config['LOG_FILE']),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# --- Constants ---
UPLOAD_FOLDER = app.config['UPLOAD_FOLDER']
POISONED_FOLDER = app.config['POISONED_FOLDER']
ALLOWED_EXTENSIONS = app.config['ALLOWED_EXTENSIONS']

# Initialize core components
feature_extractor = FeatureExtractor()
request_generator = ResponsePoisoner()
optimization_manager = OptimizationManager()
#forensics_analyzer = ForensicsAnalyzer()

# Validate OAuth configurations
oauth_providers = {
    'Google': bool(os.getenv('GOOGLE_CLIENT_ID') and os.getenv('GOOGLE_CLIENT_SECRET')),
    'Microsoft': bool(os.getenv('MICROSOFT_CLIENT_ID') and os.getenv('MICROSOFT_CLIENT_SECRET'))
}

for provider, is_configured in oauth_providers.items():
    if not is_configured:
        logger.warning(f"{provider} OAuth configuration is incomplete. {provider} sign-in may not work properly.")

config_class.init_app(app)

# --- SocketIO Log Callback ---
def socketio_log_callback(message: str, level: str = 'info'):
    """Send log messages to frontend via SocketIO."""
    socketio.emit('system_log', {'message': message, 'type': level, 'timestamp': datetime.now().isoformat()})

# Initialize system services with SocketIO callback
system_services.get_system_services(log_callback=socketio_log_callback)

# --- Robust Firebase Admin SDK Initialization ---
try:
    # Get the absolute path to the directory where this script is located
    base_dir = os.path.dirname(os.path.abspath(__file__))
    # Create the full, reliable path to the service account key
    key_path = os.path.join(base_dir, 'serviceAccountKey.json')

    if not os.path.exists(key_path):
        raise FileNotFoundError(f"serviceAccountKey.json not found at {key_path}")

    cred = credentials.Certificate(key_path)

    # Initialize the app if it hasn't been already
    firebase_app = None
    if not firebase_admin._apps:
        firebase_app = firebase_admin.initialize_app(cred)
    else:
        firebase_app = firebase_admin.get_app() # Get the default app if already initialized

    firebase_auth.init_app(firebase_app) # Pass the initialized app to the auth manager

    firestore_db = firestore.client()
    logger.info("[FIREBASE] Admin SDK initialized successfully")
    
except Exception as e:
    logger.error(f"[FIREBASE] Failed to initialize Admin SDK: {e}")
    firestore_db = None

# --- Firebase Auth Route ---
@app.route('/api/auth/firebase', methods=['POST'])
def firebase_auth_handler():
    try:
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'error': 'No data provided'}), 400
            
        id_token = data.get('idToken')
        is_registration = data.get('isRegistration', False)
        provider = data.get('provider', 'unknown')
        
        if not id_token:
            return jsonify({'success': False, 'error': 'No ID token provided'}), 400
        
        # Verify Firebase ID token
        from firebase_admin import auth
        try:
            decoded_token = auth.verify_id_token(id_token)
            email = decoded_token.get('email')
            name = decoded_token.get('name', email.split('@')[0] if email else 'Unknown')
            firebase_uid = decoded_token.get('uid')
        except Exception as token_error:
            logger.error(f"[AUTH] Token verification failed: {token_error}")
            return jsonify({'success': False, 'error': 'Invalid authentication token'}), 401
        
        if not email:
            return jsonify({'success': False, 'error': 'No email in authentication token'}), 400
        
        # Check if user exists in local database
        user = User.query.filter_by(email=email).first()
        
        if not user:
            if is_registration:
                # Create new user for registration
                username = email.split('@')[0]
                password_hash = bcrypt.generate_password_hash('oauth_user').decode('utf-8')
                user = User(username=username, full_name=name, email=email, password_hash=password_hash)
                db.session.add(user)
                db.session.commit()
                
                # Sync to Firestore
                if firestore_db:
                    try:
                        user_data = {
                            'username': user.username,
                            'full_name': user.full_name,
                            'email': user.email,
                            'firebase_uid': firebase_uid,
                            'created_at': user.created_at.isoformat() if user.created_at else datetime.utcnow().isoformat(),
                            'auth_method': provider,
                            'last_login': datetime.utcnow().isoformat()
                        }
                        user_ref = firestore_db.collection('users').document(user.email)
                        user_ref.set(user_data)
                        logger.info(f"[AUTH] OAuth user synced to Firestore: {username}")
                    except Exception as firestore_error:
                        logger.warning(f"[AUTH] Firestore sync failed for OAuth user {username}: {firestore_error}")
                
                socketio_log_callback(f"[AUTH] New {provider} user registered: {username}", 'system')
            else:
                return jsonify({'success': False, 'error': 'User not found. Please register first.'}), 404
        else:
            # Update last login in Firestore
            if firestore_db:
                try:
                    user_ref = firestore_db.collection('users').document(user.email)
                    user_ref.update({
                        'last_login': datetime.utcnow().isoformat(),
                        'firebase_uid': firebase_uid
                    })
                except Exception as firestore_error:
                    logger.warning(f"[AUTH] Failed to update last login in Firestore for {user.username}: {firestore_error}")
        
        # Create session
        session['user'] = {
            'email': user.email, 
            'full_name': user.full_name, 
            'username': user.username
        }
        
        logger.info(f"[AUTH] {provider.title()} user logged in: {user.email}")
        socketio_log_callback(f"[AUTH] {provider.title()} user {user.username} logged in", 'system')
        
        return jsonify({'success': True, 'message': 'Authentication successful'})
        
    except Exception as e:
        logger.error(f"[AUTH] Firebase authentication error: {e}")
        return jsonify({'success': False, 'error': f'Authentication failed: {str(e)}'}), 500
    
# --- User Model ---
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def verify_password(self, password):
        return bcrypt.check_password_hash(self.password_hash, password)

# --- Decorators ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session:
            flash('You must be logged in to view this page.', 'error')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

# --- Page Rendering Routes ---
@app.route('/')
def index():
    firebase_config = {
        'FIREBASE_WEB_API_KEY': app.config.get('FIREBASE_WEB_API_KEY', ''),
        'FIREBASE_AUTH_DOMAIN': app.config.get('FIREBASE_AUTH_DOMAIN', ''),
        'FIREBASE_PROJECT_ID': app.config.get('FIREBASE_PROJECT_ID', ''),
    }
    return render_template('index.html', config=firebase_config)

@app.route('/dashboard')
@login_required
def dashboard():
    """Render the main dashboard with combined features from both designs."""
    return render_template('dashboard.html', user=session['user'])

@app.route('/image_poisoning')
@login_required
def image_poisoning():
    return render_template('image_poisoning.html')

@app.route('/watermark_detection')
@login_required
def watermark_detection():
    return render_template('watermark_detection.html')

@app.route('/forensics')
@login_required
def forensics_dashboard():
    return render_template('forensics.html')

@app.route('/tutorials')
def tutorials():
    return render_template('tutorials.html')

# --- Authentication Routes ---
@app.route('/login', methods=['POST'])
def login():
    email = request.form.get('email')
    password = request.form.get('password')
    
    user_db = User.query.filter_by(email=email).first()
    if user_db and user_db.verify_password(password):
        # Update last login in Firestore
        if firestore_db:
            try:
                user_ref = firestore_db.collection('users').document(user_db.email)
                # Check if user exists in Firestore, create if not
                user_doc = user_ref.get()
                if not user_doc.exists:
                    # Create user in Firestore if doesn't exist
                    user_data = {
                        'username': user_db.username,
                        'full_name': user_db.full_name,
                        'email': user_db.email,
                        'created_at': user_db.created_at.isoformat() if user_db.created_at else datetime.utcnow().isoformat(),
                        'auth_method': 'local',
                        'last_login': datetime.utcnow().isoformat()
                    }
                    user_ref.set(user_data)
                else:
                    # Update last login
                    user_ref.update({'last_login': datetime.utcnow().isoformat()})
            except Exception as firestore_error:
                logger.warning(f"[AUTH] Firestore sync failed during login for {user_db.username}: {firestore_error}")
        
        session['user'] = {'email': user_db.email, 'full_name': user_db.full_name, 'username': user_db.username}
        logger.info(f"[AUTH] User logged in: {user_db.email}")
        socketio_log_callback(f"[AUTH] User {user_db.username} logged in", 'system')
        return redirect(url_for('dashboard'))
    else:
        logger.warning(f"[AUTH] Failed login attempt for: {email}")
        flash("Invalid credentials", "error")
        return redirect(url_for('index'))
    
@app.route('/register', methods=['POST'])
def register():
    full_name = request.form.get('full-name')
    email = request.form.get('reg-email')
    password = request.form.get('reg-password')
    username = email.split('@')[0] if email else 'unknown'
    
    if User.query.filter_by(email=email).first():
        flash("Email already registered.", "error")
        return redirect(url_for('index'))
    
    if not email:
        flash("Email is required", "error")
        return redirect(url_for('index'))
    
    if not password:
        flash("Password is required", "error")
        return redirect(url_for('index'))
    
    if len(password) < 6:
        flash("Password must be at least 6 characters long", "error")
        return redirect(url_for('index'))
    
    if not full_name:
        flash("Full name is required", "error")
        return redirect(url_for('index'))

    try:
        password_hash = bcrypt.generate_password_hash(password).decode('utf-8')
        new_user = User(username=username, full_name=full_name, email=email, password_hash=password_hash)
        db.session.add(new_user)
        db.session.commit()

        # Sync to Firestore if available
        if firestore_db:
            try:
                user_data = {
                    'username': new_user.username,
                    'full_name': new_user.full_name,
                    'email': new_user.email,
                    'created_at': new_user.created_at.isoformat() if new_user.created_at else datetime.utcnow().isoformat(),
                    'auth_method': 'local'
                }
                user_ref = firestore_db.collection('users').document(new_user.email)
                user_ref.set(user_data)
                logger.info(f"[AUTH] User synced to Firestore: {username}")
            except Exception as firestore_error:
                logger.warning(f"[AUTH] Firestore sync failed for {username}: {firestore_error}")
                # Continue even if Firestore sync fails

        session['user'] = {'email': new_user.email, 'full_name': new_user.full_name, 'username': new_user.username}
        
        logger.info(f"[AUTH] New user registered: {username}")
        socketio_log_callback(f"[AUTH] New user registered: {username}", 'system')
        flash("Registration successful!", "success")
        return redirect(url_for('dashboard'))
        
    except Exception as e:
        logger.error(f"[AUTH] Registration error: {e}")
        flash("Registration failed. Please try again.", "error")
        return redirect(url_for('index'))
    
@app.route('/logout')
def logout():
    if 'user' in session:
        socketio_log_callback(f"[AUTH] User {session['user']['username']} logged out", 'system')
    session.clear()
    flash("You have been logged out.", "success")
    # url_for expects the endpoint name, not a path
    return redirect(url_for('index'))

# === REFACTORED: System Control API Routes ===

@app.route('/api/tunnel/start', methods=['POST'])
@login_required
def start_tunnel():
    """Start system-wide tunnel for comprehensive traffic capture."""
    socketio_log_callback("[API] System-wide tunnel start requested", 'system')
    result = system_services.start_system_wide_tunnel()
    socketio_log_callback(f"[API] Tunnel start result: {result['message']}", result['status'])
    return jsonify(result)

@app.route('/api/tunnel/stop', methods=['POST'])
@login_required
def stop_tunnel():
    """Stop system-wide tunnel."""
    socketio_log_callback("[API] System-wide tunnel stop requested", 'system')
    result = system_services.stop_system_wide_tunnel()
    socketio_log_callback(f"[API] Tunnel stop result: {result['message']}", result['status'])
    return jsonify(result)

@app.route('/api/browser/launch', methods=['POST'])
@login_required
def launch_browser():
    """Launch protected browser instance."""
    browser = request.get_json().get('browser', 'chromium')
    socketio_log_callback(f"[API] Protected {browser} browser launch requested", 'system')
    result = system_services.launch_protected_browser(browser)
    socketio_log_callback(f"[API] Browser launch result: {result['message']}", result['status'])
    return jsonify(result)

@app.route('/api/poisoning/start', methods=['POST'])
@login_required
def start_poisoning():
    """Start intelligent poisoning campaign using recorded traffic."""
    data = request.get_json() or {}
    duration = data.get('duration_minutes', 30)
    timing_pattern = data.get('timing_pattern', 'steady')
    
    socketio_log_callback(f"[API] Poisoning campaign start requested ({duration} min, {timing_pattern} timing)", 'system')
    result = system_services.start_poisoning_campaign(duration, timing_pattern)
    socketio_log_callback(f"[API] Poisoning start result: {result['message']}", result['status'])
    return jsonify(result)

@app.route('/api/poisoning/stop', methods=['POST'])
@login_required
def stop_poisoning():
    """Stop active poisoning campaign."""
    socketio_log_callback("[API] Poisoning campaign stop requested", 'system')
    result = system_services.stop_poisoning_campaign()
    socketio_log_callback(f"[API] Poisoning stop result: {result['message']}", result['status'])
    return jsonify(result)

@app.route('/api/traffic/analysis', methods=['GET'])
@login_required
def get_traffic_analysis():
    """Get detailed traffic analysis."""
    analysis = system_services.get_traffic_analysis()
    return jsonify(analysis)

@app.route('/api/system/shutdown', methods=['POST'])
@login_required
def shutdown_system():
    """Shutdown all system services."""
    socketio_log_callback("[API] System shutdown requested", 'system')
    result = system_services.shutdown_all_services()
    socketio_log_callback(f"[API] Shutdown result: {result['message']}", result['status'])
    return jsonify(result)

# === Image Poisoning API Routes ===

@app.route('/api/stream-poison', methods=['POST'])
def api_stream_poison():
    """
    Receives an image, runs the poisoning pipeline, and streams
    progress updates back to the client.
    """
    if 'user' not in session:
        return jsonify({'error': 'Not authenticated'}), 401
        
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
        
    file = request.files['file']
    
    if file.filename == '' or not allowed_file(file.filename):
        return jsonify({'error': 'Invalid file type'}), 400
    
    try:
        timestamp = int(time.time())
        filename = f"{timestamp}_{secure_filename(file.filename)}"
        original_path = os.path.join(UPLOAD_FOLDER, filename)
        file.save(original_path)
        logger.info(f"[IMAGE] Starting poison stream for '{filename}'")

        def generate_updates():
            pipeline_generator = run_poison_pipeline(original_path, POISONED_FOLDER)
            final_path = None
            try:
                while True:
                    update = next(pipeline_generator)
                    yield f"data: {update}\n\n"
                    time.sleep(0.1) 
            except StopIteration as e:
                final_path = e.value
            
            if final_path:
                logger.info(f"[IMAGE] Stream complete. Poisoned image at '{final_path}'")
                final_filename = os.path.basename(final_path)
                final_url = url_for('static', filename=f'poisoned/{final_filename}')
                completion_data = {
                    "status": "Complete", 
                    "progress": 100, 
                    "url": final_url,
                    "filename": final_filename
                }
                yield f"data: {json.dumps(completion_data)}\n\n"
            else:
                logger.error("[IMAGE] Stream failed. Pipeline did not return a valid path.")

        return Response(stream_with_context(generate_updates()), mimetype='text/event-stream')
        
    except Exception as e:
        logger.error(f"[IMAGE] Poisoning stream failed to start: {e}")
        return jsonify({'error': str(e)}), 500
        
    except Exception as e:
        error_msg = f"Image poisoning error: {str(e)}"
        socketio_log_callback(f"[ImagePoison] {error_msg}", 'error')
        return jsonify({'status': 'error', 'message': error_msg})

@app.route('/api/watermark/detect', methods=['POST'])
def api_watermark_detect():
    """Detect watermarks in uploaded image using the new module."""
    if 'user' not in session:
        return jsonify({'error': 'Not authenticated'}), 401
        
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
        
    file = request.files['file']
    if file.filename == '' or not allowed_file(file.filename):
        return jsonify({'error': 'Invalid file type'}), 400
    
    temp_path = ""
    try:
        timestamp = int(time.time())
        filename = f"detect_{timestamp}_{secure_filename(file.filename)}"
        temp_path = os.path.join(UPLOAD_FOLDER, filename)
        file.save(temp_path)
        
        # Use the new extraction function
        result = extract_watermark(temp_path)
        
        return jsonify(result)
            
    except Exception as e:
        logger.error(f"[WATERMARK] Detection error: {e}")
        return jsonify({'error': str(e)}), 500
    finally:
        # Clean up the temporary file
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)

# === SocketIO Event Handlers ===

@socketio.on('connect')
def handle_connect():
    """Handle client connection."""
    if 'user' in session:
        logger.info(f"[SocketIO] User {session['user']['username']} connected")
        emit('system_log', {
            'message': f"[SocketIO] Connected to Styx dashboard",
            'type': 'system',
            'timestamp': datetime.now().isoformat()
        })
    else:
        logger.warning("[SocketIO] Unauthenticated connection attempt")

@socketio.on('disconnect')
def handle_disconnect():
    """Handle client disconnection."""
    if 'user' in session:
        logger.info(f"[SocketIO] User {session['user']['username']} disconnected")

@socketio.on('request_status')
def handle_status_request():
    """Handle status request from frontend."""
    if 'user' not in session:
        return
    
    status = system_services.get_system_status()
    emit('status_update', status)

@socketio.on('request_traffic_stats')
def handle_traffic_stats_request():
    """Handle traffic statistics request."""
    if 'user' not in session:
        return
    
    analysis = system_services.get_traffic_analysis()
    emit('traffic_stats', analysis)

# === Error Handlers ===

@app.errorhandler(404)
def not_found_error(error):
    return render_template('error.html', error_code=404, error_message="Page not found"), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('error.html', error_code=500, error_message="Internal server error"), 500

# --- Utility Functions ---

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route('/static/poisoned/<path:filename>')
def serve_poisoned_file(filename):
    return send_from_directory(POISONED_FOLDER, filename)


@app.route('/static/<path:filename>')
def static_files(filename):
    return send_from_directory('static', filename)

# === Cleanup on App Shutdown ===

import atexit

def cleanup_on_exit():
    """Cleanup system services when Flask app shuts down."""
    try:
        system_services.shutdown_all_services()
        logger.info("[CLEANUP] System services shut down on exit")
    except Exception as e:
        logger.error(f"[CLEANUP] Error during shutdown: {e}")

atexit.register(cleanup_on_exit)

# --- Live Status Update Thread ---

@app.route('/api/initial-status', methods=['GET']) #initial status route
@login_required
def get_initial_status():
    """
    Provides a complete snapshot of the system status for initial page load.
    """
    status = system_services.get_system_status()
    return jsonify(status)

def status_pusher_thread():
    """A background thread that continuously pushes status updates to clients."""
    while True:
        status = system_services.get_system_status() 
        socketio.emit('status_update', status)
        time.sleep(3)

@socketio.on('connect')
def handle_connect():
    global thread
    if thread is None:
        thread = Thread(target=status_pusher_thread)
        thread.daemon = True
        thread.start()