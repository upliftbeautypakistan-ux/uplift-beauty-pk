from flask import Flask, render_template, request, jsonify, redirect, url_for, session, flash, make_response, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta
from functools import wraps
import os
import random
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import logging
import sys
import re
import secrets
import threading
from urllib.parse import urlparse, quote
from markupsafe import escape
from dotenv import load_dotenv

# Load secrets from a .env file next to this script (never commit .env)
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'))

# Windows consoles can't print emoji with the default codepage
try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass
# ============================================================================
# APP CONFIGURATION - OPTIMIZED FOR PRODUCTION
# ============================================================================

app = Flask(__name__)

# Auto-detect environment
IS_PRODUCTION = os.path.exists('/var/www/uplift_app') or os.environ.get('FLASK_ENV') == 'production'

SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY:
    if IS_PRODUCTION:
        raise RuntimeError('SECRET_KEY environment variable must be set in production')
    SECRET_KEY = 'dev-only-insecure-key'
app.config['SECRET_KEY'] = SECRET_KEY

# Session cookie hardening (SameSite=Lax blocks most cross-site form attacks)
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['REMEMBER_COOKIE_HTTPONLY'] = True
app.config['REMEMBER_COOKIE_SAMESITE'] = 'Lax'
if IS_PRODUCTION:
    app.config['SESSION_COOKIE_SECURE'] = True
    app.config['REMEMBER_COOKIE_SECURE'] = True

# Configure logging (production: warnings and errors to the host's log stream)
if IS_PRODUCTION:
    log_handlers = [logging.StreamHandler()]
    if os.path.isdir('/var/www/uplift_app'):
        log_handlers.append(logging.FileHandler('/var/www/uplift_app/error.log'))
    logging.basicConfig(level=logging.WARNING, format='%(asctime)s - %(levelname)s - %(message)s', handlers=log_handlers)
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
else:
    logging.basicConfig(level=logging.INFO)

# Behind a hosting proxy (Render, Cloudflare): trust X-Forwarded-* so URLs use https and the real host
if IS_PRODUCTION:
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

# Database Configuration
if IS_PRODUCTION:
    print("🚀 PRODUCTION MODE: Using DATABASE_URL")
    database_url = os.environ.get('DATABASE_URL', '')
    if not database_url:
        raise RuntimeError('DATABASE_URL environment variable must be set in production')
    if database_url.startswith('postgres://'):  # some hosts give the old scheme name
        database_url = 'postgresql://' + database_url[len('postgres://'):]
    app.config['SQLALCHEMY_DATABASE_URI'] = database_url
    UPLOAD_FOLDER = os.environ.get('UPLOAD_FOLDER', os.path.join(app.root_path, 'static', 'uploads'))
    
    # Small connection pool (free database plans allow few connections)
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
        'pool_pre_ping': True,
        'pool_recycle': 280,
        'pool_size': 3,        # Small pool for VPS
        'max_overflow': 5,
        'pool_timeout': 30,
    }
else:
    print("💻 DEVELOPMENT MODE: Using SQLite Database")
    app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///blissful_beauty.db')
    UPLOAD_FOLDER = 'static/uploads'
    
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
        'pool_pre_ping': True,
        'pool_recycle': 300,
        'pool_size': 2,
        'max_overflow': 3,
    }

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 86400 if IS_PRODUCTION else 0  # let browsers/Cloudflare cache static files
app.config['SQLALCHEMY_ECHO'] = False  # ✅ CRITICAL: Disable SQL logging

# Image Upload Configuration
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

# Create upload folder
try:
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    if os.name != 'nt' and IS_PRODUCTION:
        os.chmod(UPLOAD_FOLDER, 0o755)
    if not IS_PRODUCTION:
        print(f"✅ Upload folder ready: {UPLOAD_FOLDER}")
except Exception as e:
    if not IS_PRODUCTION:
        print(f"⚠️ Warning: {e}")

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# Email Configuration
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME', '')
app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD', '')

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Please login to access this page.'
login_manager.login_message_category = 'info'










from markupsafe import Markup

@app.after_request
def cleanup(response):
    """Clean up after each request"""
    try:
        db.session.remove()
    except:
        pass
    return response

@app.template_filter('format_description')
def format_description(text):
    if not text:
        return ''
    formatted = text.replace('\n', '<br>')
    return Markup(formatted)

@app.template_filter('preserve_whitespace')
def preserve_whitespace(text):
    if not text:
        return ''
    return Markup(f'<div style="white-space: pre-wrap; line-height: 1.8;">{text}</div>')

@app.context_processor
def utility_processor():
    return dict(
        format_description=format_description,
        preserve_whitespace=preserve_whitespace
    )

# ============================================================================
# HELPER FUNCTION - Conditional Logging
# ============================================================================

def log_action(message):
    """Only log in development mode"""
    if not IS_PRODUCTION:
        print(message)
    else:
        app.logger.info(message)





# ============================================================================
# CART HELPER FUNCTIONS - ADD THESE AFTER YOUR EXISTING HELPER FUNCTIONS
# ============================================================================

# ============================================================================
# CART HELPER FUNCTIONS
# ============================================================================

def get_cart_items():
    """Get cart items for both logged-in users and guests"""
    if current_user.is_authenticated:
        # Logged-in user: get from database
        return Cart.query.filter_by(user_id=current_user.id).all()
    else:
        # Guest: get from session
        guest_cart = session.get('guest_cart', [])
        cart_items = []
        for item in guest_cart:
            product = Product.query.get(item['product_id'])
            if product:
                # Create a temporary cart item object
                cart_item = type('obj', (object,), {
                    'id': f"guest_{item['product_id']}",
                    'product': product,
                    'quantity': item['quantity'],
                    'product_id': item['product_id']
                })()
                cart_items.append(cart_item)
        return cart_items

def get_cart_count():
    """Get total items in cart"""
    if current_user.is_authenticated:
        return Cart.query.filter_by(user_id=current_user.id).count()
    else:
        return len(session.get('guest_cart', []))

def add_to_guest_cart(product_id, quantity=1):
    """Add item to guest cart (session)"""
    if 'guest_cart' not in session:
        session['guest_cart'] = []
    
    guest_cart = session['guest_cart']
    
    # Check if product already in cart
    for item in guest_cart:
        if item['product_id'] == product_id:
            item['quantity'] += quantity
            session.modified = True
            return True
    
    # Add new item
    guest_cart.append({
        'product_id': product_id,
        'quantity': quantity
    })
    session.modified = True
    return True

def update_guest_cart_quantity(product_id, quantity):
    """Update quantity in guest cart"""
    if 'guest_cart' not in session:
        return False
    
    guest_cart = session['guest_cart']
    for item in guest_cart:
        if item['product_id'] == product_id:
            if quantity <= 0:
                guest_cart.remove(item)
            else:
                item['quantity'] = quantity
            session.modified = True
            return True
    return False

def remove_from_guest_cart(product_id):
    """Remove item from guest cart"""
    if 'guest_cart' not in session:
        return False
    
    guest_cart = session['guest_cart']
    for item in guest_cart:
        if item['product_id'] == product_id:
            guest_cart.remove(item)
            session.modified = True
            return True
    return False

def clear_guest_cart():
    """Clear guest cart"""
    session.pop('guest_cart', None)
    session.modified = True

def merge_guest_cart_to_user(user_id):
    """Merge guest cart into user's database cart on login"""
    if 'guest_cart' not in session:
        return
    
    guest_cart = session.get('guest_cart', [])
    for item in guest_cart:
        # Check if product already in user's cart
        cart_item = Cart.query.filter_by(
            user_id=user_id,
            product_id=item['product_id']
        ).first()
        
        if cart_item:
            cart_item.quantity += item['quantity']
        else:
            cart_item = Cart(
                user_id=user_id,
                product_id=item['product_id'],
                quantity=item['quantity']
            )
            db.session.add(cart_item)
    
    db.session.commit()
    clear_guest_cart()




















# ============================================================================
# FAVICON ROUTE - NEW
# ============================================================================
@app.route('/favicon.ico')
def favicon():
    """Serve favicon from URL"""
    return redirect(url_for('static', filename='images/logo.png'))

# Rest of your code remains exactly the same...
# (I'm not including the rest to keep this focused on the changes)
# ============================================================================
# DATABASE MODELS
# ============================================================================
class Wishlist(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    product = db.relationship('Product')

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    first_name = db.Column(db.String(100))
    last_name = db.Column(db.String(100))
    is_admin = db.Column(db.Boolean, default=False)
    is_verified = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class OTP(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(150), nullable=False)
    otp_code = db.Column(db.String(6), nullable=False)
    purpose = db.Column(db.String(50), nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    is_used = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    slug = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text)
    parent_id = db.Column(db.Integer, db.ForeignKey('category.id'))
    children = db.relationship('Category', backref=db.backref('parent', remote_side=[id]))

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    slug = db.Column(db.String(200), unique=True, nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Float, nullable=False)
    compare_price = db.Column(db.Float)
    image_url = db.Column(db.String(500))
    stock_quantity = db.Column(db.Integer, default=0)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'))
    is_featured = db.Column(db.Boolean, default=False)
    is_bestseller = db.Column(db.Boolean, default=False)
    is_active = db.Column(db.Boolean, default=True)
    badge = db.Column(db.String(40))          # optional label on cards, e.g. "New" or "Best Seller"
    ingredients = db.Column(db.Text)          # product page tabs
    benefits = db.Column(db.Text)
    how_to_use = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def in_stock(self):
        return (self.stock_quantity or 0) > 0

    @property
    def discount_percent(self):
        if self.compare_price and self.price is not None and self.compare_price > self.price:
            return int(round((self.compare_price - self.price) / self.compare_price * 100))
        return 0
    
class HeroSlide(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    image_url = db.Column(db.String(500), nullable=False)
    title = db.Column(db.String(200))
    subtitle = db.Column(db.String(200))
    order = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class RoutineImage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    image_url = db.Column(db.String(500), nullable=False)
    title = db.Column(db.String(200))
    link_url = db.Column(db.String(500))  # where the card goes when clicked (e.g. a collection)
    description = db.Column(db.Text)
    order = db.Column(db.Integer, default=0)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Bundle(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    image_url = db.Column(db.String(500))
    price = db.Column(db.Float, nullable=False)
    original_price = db.Column(db.Float)
    is_active = db.Column(db.Boolean, default=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Review(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    author_name = db.Column(db.String(100), nullable=False)
    rating = db.Column(db.Integer, default=5)
    text = db.Column(db.Text, nullable=False)
    image_url = db.Column(db.String(500))
    is_featured = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class BundleImage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    image_url = db.Column(db.String(500), nullable=False)
    title = db.Column(db.String(200))
    description = db.Column(db.Text)
    price = db.Column(db.Float)
    compare_price = db.Column(db.Float)  # ADD THIS LINE
    order = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class SiteSetting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False)
    value = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class EditableContent(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    section = db.Column(db.String(100), nullable=False)
    key = db.Column(db.String(100), nullable=False)
    value = db.Column(db.Text)
    content_type = db.Column(db.String(50), default='text')
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    __table_args__ = (db.UniqueConstraint('section', 'key', name='_section_key_uc'),)

class Cart(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    product = db.relationship('Product')

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(50), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    total_amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(50), default='pending')
    shipping_first_name = db.Column(db.String(100))
    shipping_last_name = db.Column(db.String(100))
    shipping_address = db.Column(db.String(500))
    shipping_city = db.Column(db.String(100))
    shipping_postal_code = db.Column(db.String(20))
    shipping_country = db.Column(db.String(100))
    shipping_phone = db.Column(db.String(20))
    email = db.Column(db.String(150))  # customer email (guests too), for confirmations/updates
    payment_method = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    order_items = db.relationship('OrderItem', backref='order', lazy=True)

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Float, nullable=False)
    total = db.Column(db.Float, nullable=False)
    product = db.relationship('Product')



class ProductImage(db.Model):
    """Multiple images for each product"""
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    image_url = db.Column(db.String(500), nullable=False)
    order = db.Column(db.Integer, default=0)
    is_primary = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class ProductReview(db.Model):
    """Customer reviews for products"""
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    author_name = db.Column(db.String(100), nullable=False)
    rating = db.Column(db.Integer, nullable=False)  # 1-5 stars
    comment = db.Column(db.Text, nullable=False)
    is_verified = db.Column(db.Boolean, default=False)
    is_approved = db.Column(db.Boolean, default=False)  # new reviews wait for admin approval
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    product = db.relationship('Product', backref='reviews')


class StockAlert(db.Model):
    """A customer asking to be told when a sold-out product is back in stock."""
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    email = db.Column(db.String(150))
    phone = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    notified_at = db.Column(db.DateTime)
    product = db.relationship('Product')


class NewsletterSubscriber(db.Model):
    """Emails collected by the newsletter form (visible/exportable in admin)."""
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(150), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


def ensure_schema():
    """Create new tables and add columns that older databases are missing.

    The project has no migration history, so this keeps an existing live
    database (MySQL or SQLite) in step with the models without losing data.
    """
    from sqlalchemy import inspect, text
    db.create_all()  # creates missing tables only, never touches existing ones
    inspector = inspect(db.engine)
    wanted = {
        'order': [('email', 'VARCHAR(150)')],
        'product': [('badge', 'VARCHAR(40)'), ('ingredients', 'TEXT'), ('benefits', 'TEXT'), ('how_to_use', 'TEXT')],
        'routine_image': [('link_url', 'VARCHAR(500)')],
    }
    for table, columns in wanted.items():
        if not inspector.has_table(table):
            continue
        existing = {c['name'] for c in inspector.get_columns(table)}
        for name, ddl in columns:
            if name not in existing:
                quoted = f'`{table}`' if db.engine.dialect.name == 'mysql' else f'"{table}"'
                with db.engine.begin() as conn:
                    conn.execute(text(f'ALTER TABLE {quoted} ADD COLUMN {name} {ddl}'))
                log_action(f'Added missing column {table}.{name}')
# ============================================================================
# EMAIL FUNCTIONS
# ============================================================================

def email_configured():
    return bool(os.environ.get('BREVO_API_KEY') or (app.config.get('MAIL_USERNAME') and app.config.get('MAIL_PASSWORD')))


def _mail_sender():
    sender = os.environ.get('MAIL_FROM') or app.config.get('MAIL_USERNAME') or ''
    try:
        name = get_site_info()['brand_name'].title()
    except Exception:
        name = 'Uplift'
    return sender, name


def send_email(to_email, subject, body):
    """Send an HTML email. Uses the Brevo HTTP API when BREVO_API_KEY is set
    (works on hosts that block SMTP, like Render's free plan), otherwise Gmail SMTP."""
    try:
        api_key = os.environ.get('BREVO_API_KEY')
        if api_key:
            import json
            import urllib.request
            sender, name = _mail_sender()
            payload = json.dumps({
                'sender': {'email': sender, 'name': name},
                'to': [{'email': to_email}],
                'subject': subject,
                'htmlContent': body,
            }).encode('utf-8')
            req = urllib.request.Request('https://api.brevo.com/v3/smtp/email', data=payload, method='POST',
                                         headers={'api-key': api_key, 'Content-Type': 'application/json',
                                                  'Accept': 'application/json'})
            with urllib.request.urlopen(req, timeout=15) as resp:
                return 200 <= resp.status < 300

        msg = MIMEMultipart()
        msg['From'] = app.config['MAIL_USERNAME']
        msg['To'] = to_email
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'html'))
        server = smtplib.SMTP(app.config['MAIL_SERVER'], app.config['MAIL_PORT'], timeout=15)
        server.starttls()
        server.login(app.config['MAIL_USERNAME'], app.config['MAIL_PASSWORD'])
        server.sendmail(app.config['MAIL_USERNAME'], to_email, msg.as_string())
        server.quit()
        return True
    except Exception as e:
        app.logger.error(f"Email error: {str(e)}")
        return False


def send_email_async(to_email, subject, body):
    """Send an email without making the customer wait for the mail server."""
    if not to_email or not email_configured():
        return
    threading.Thread(target=send_email, args=(to_email, subject, body), daemon=True).start()

def generate_otp():
    return str(secrets.randbelow(900000) + 100000)


def safe_next_url(target):
    """Only allow redirects to paths on this site (blocks open redirects)."""
    if not target:
        return None
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or not target.startswith('/') or target.startswith('//') or '\\' in target:
        return None
    return target

def send_otp_email(email, otp_code, purpose='registration'):
    if purpose == 'registration':
        subject = 'Verify Your Uplift Account'
        body = f"""
        <html>
            <body style="font-family: Arial, sans-serif; background: linear-gradient(135deg, #FFE5F0 0%, #FFF5F9 100%); padding: 40px;">
                <div style="max-width: 600px; margin: 0 auto; background: white; border-radius: 20px; padding: 40px; box-shadow: 0 10px 30px rgba(255, 105, 180, 0.2);">
                    <h1 style="color: #FF69B4; text-align: center; margin-bottom: 30px;">Welcome to Uplift!</h1>
                    <p style="font-size: 16px; color: #333; margin-bottom: 20px;">Thank you for registering with us. Please use the following OTP to verify your account:</p>
                    <div style="background: linear-gradient(135deg, #FFC7E3 0%, #FFB6D9 100%); color: white; font-size: 32px; font-weight: bold; text-align: center; padding: 20px; border-radius: 15px; margin: 30px 0; letter-spacing: 8px;">
                        {otp_code}
                    </div>
                    <p style="font-size: 14px; color: #666; text-align: center;">This OTP will expire in 10 minutes.</p>
                    <p style="font-size: 14px; color: #666; margin-top: 30px;">If you didn't request this, please ignore this email.</p>
                    <hr style="border: none; border-top: 2px solid #FFE5F0; margin: 30px 0;">
                    <p style="font-size: 12px; color: #999; text-align: center;">© 2024 Uplift. All rights reserved.</p>
                </div>
            </body>
        </html>
        """
    else:
        subject = 'Reset Your Uplift Password'
        body = f"""
        <html>
            <body style="font-family: Arial, sans-serif; background: linear-gradient(135deg, #FFE5F0 0%, #FFF5F9 100%); padding: 40px;">
                <div style="max-width: 600px; margin: 0 auto; background: white; border-radius: 20px; padding: 40px; box-shadow: 0 10px 30px rgba(255, 105, 180, 0.2);">
                    <h1 style="color: #FF69B4; text-align: center; margin-bottom: 30px;">Password Reset Request</h1>
                    <p style="font-size: 16px; color: #333; margin-bottom: 20px;">We received a request to reset your password. Use the following OTP to reset your password:</p>
                    <div style="background: linear-gradient(135deg, #FFC7E3 0%, #FFB6D9 100%); color: white; font-size: 32px; font-weight: bold; text-align: center; padding: 20px; border-radius: 15px; margin: 30px 0; letter-spacing: 8px;">
                        {otp_code}
                    </div>
                    <p style="font-size: 14px; color: #666; text-align: center;">This OTP will expire in 10 minutes.</p>
                    <p style="font-size: 14px; color: #666; margin-top: 30px;">If you didn't request this, please ignore this email and your password will remain unchanged.</p>
                    <hr style="border: none; border-top: 2px solid #FFE5F0; margin: 30px 0;">
                    <p style="font-size: 12px; color: #999; text-align: center;">© 2024 Uplift. All rights reserved.</p>
                </div>
            </body>
        </html>
        """
    return send_email(email, subject, body)

# ============================================================================
# LOGIN MANAGER
# ============================================================================

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# ============================================================================
# ADMIN DECORATOR
# ============================================================================

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin:
            flash('Access denied. Admin privileges required.', 'error')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    decorated_function.__name__ = f.__name__
    return decorated_function

# ============================================================================
# CACHE BUSTING HELPER
# ============================================================================

@app.after_request
def add_header(response):
    if '/admin' in request.path:
        response.cache_control.no_store = True
        response.cache_control.no_cache = True
        response.cache_control.must_revalidate = True
        response.cache_control.max_age = 0
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    return response

# ============================================================================
# CONTEXT PROCESSOR
# ============================================================================

@app.context_processor
def inject_settings():
    settings = {}
    all_settings = SiteSetting.query.all()
    for setting in all_settings:
        settings[setting.key] = setting.value
    return dict(settings=settings)

# ============================================================================
# SEO HELPERS
# ============================================================================

# Public site address used in canonical links, sitemap and share previews,
# e.g. https://www.example.com  (falls back to the current request's host)
SITE_URL = os.environ.get('SITE_URL', '').rstrip('/')
DEFAULT_SHARE_IMAGE = '/static/images/logo.png'
DEFAULT_META_DESCRIPTION = (
    'Shop Uplift skincare online in Pakistan: face wash, sunscreen, serums, creams '
    'and moisturizers. Cash on delivery available nationwide.'
)

# Pages that should not appear in Google results
NOINDEX_ENDPOINTS = {
    'cart', 'checkout', 'guest_checkout', 'login', 'register', 'forgot_password',
    'reset_password_form', 'user_orders', 'order_confirmation', 'wishlist', 'search',
}


def site_base_url():
    return SITE_URL or request.url_root.rstrip('/')


@app.template_filter('absolute_url')
def absolute_url_filter(url):
    """Turn '/static/uploads/x.jpg' into 'https://site/static/uploads/x.jpg'."""
    if not url:
        return ''
    if url.startswith(('http://', 'https://')):
        return url
    if url.startswith('//'):
        return 'https:' + url
    return site_base_url() + '/' + url.lstrip('/')


@app.context_processor
def inject_seo_helpers():
    def canonical_url():
        return site_base_url() + request.path

    def is_noindex_page():
        return request.endpoint in NOINDEX_ENDPOINTS

    return dict(
        canonical_url=canonical_url,
        is_noindex_page=is_noindex_page,
        default_meta_description=DEFAULT_META_DESCRIPTION,
        default_share_image=DEFAULT_SHARE_IMAGE,
    )


@app.route('/robots.txt')
def robots_txt():
    lines = [
        'User-agent: *',
        'Disallow: /admin',
        'Disallow: /api/',
        'Disallow: /cart',
        'Disallow: /checkout',
        'Disallow: /guest-checkout',
        'Disallow: /orders',
        'Disallow: /order-confirmation/',
        'Disallow: /wishlist',
        'Disallow: /buy-now/',
        '',
        f'Sitemap: {site_base_url()}/sitemap.xml',
    ]
    response = make_response('\n'.join(lines) + '\n')
    response.headers['Content-Type'] = 'text/plain; charset=utf-8'
    return response


@app.route('/sitemap.xml')
def sitemap_xml():
    base = site_base_url()
    entries = [
        (url_for('index'), None, '1.0'),
        (url_for('collection', slug='skincare'), None, '0.9'),
    ]
    for category in Category.query.filter(Category.slug != 'skincare').all():
        entries.append((url_for('collection', slug=category.slug), None, '0.8'))
    for product in Product.query.filter_by(is_active=True).all():
        lastmod = product.updated_at or product.created_at
        entries.append((url_for('product_detail', slug=product.slug),
                        lastmod.strftime('%Y-%m-%d') if lastmod else None, '0.9'))
    for endpoint in ('about_us', 'contact', 'shipping', 'returns', 'terms', 'privacy_policy', 'track_order'):
        entries.append((url_for(endpoint), None, '0.5'))

    xml = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, lastmod, priority in entries:
        xml.append('  <url>')
        xml.append(f'    <loc>{escape(base + path)}</loc>')
        if lastmod:
            xml.append(f'    <lastmod>{lastmod}</lastmod>')
        xml.append(f'    <priority>{priority}</priority>')
        xml.append('  </url>')
    xml.append('</urlset>')
    response = make_response('\n'.join(xml))
    response.headers['Content-Type'] = 'application/xml; charset=utf-8'
    return response


# ============================================================================
# BUSINESS INFO (one source of truth for the whole site)
# ============================================================================
# Admin > Settings is the main place to edit these. For older databases the
# matching Content Manager value is used until the admin saves Settings, and
# finally a placeholder that clearly needs replacing.
DEFAULT_LOGO_URL = '/static/images/logo.png'
SITE_PLACEHOLDERS = {
    'brand_name': 'UPLIFT',
    'logo_url': DEFAULT_LOGO_URL,
    'phone': '+92 300 0000000',
    'whatsapp': '923000000000',
    'whatsapp_text': "Hey, Let's chat about Uplift.",
    'email': 'upliftbeautypakistan@gmail.com',
    'address': 'Lahore, Pakistan',
    'facebook_url': '',
    'instagram_url': '',
    'tiktok_url': '',
    'twitter_url': '',
    'return_days': '7',
}
# settings key -> legacy Content Manager key(s)
LEGACY_CONTENT_KEYS = {
    'brand_name': ['brand_name'],
    'logo_url': ['brand_logo_url'],
    'phone': ['footer_phone'],
    'whatsapp': ['footer_whatsapp_url', 'banner_whatsapp_url'],
    'whatsapp_text': ['footer_whatsapp_text'],
    'email': ['footer_email'],
    'address': ['footer_address'],
    'facebook_url': ['footer_facebook_url', 'banner_facebook_url'],
    'instagram_url': ['footer_instagram_url', 'banner_instagram_url'],
}
# Old seeded values that must never be shown (dead or wrong)
BAD_LEGACY_VALUES = ('#', 'via.placeholder.com', 'info@uplift.com', 'shopupliftbeauty.com', 'shopblissfulbeauty', 'blissful',
                     # the two old, conflicting numbers: unknown which is right, so show placeholders
                     '3331371383', '333 1371383', '3024359709', '302 4359709')


def _usable(value):
    if value is None:
        return False
    value = str(value).strip()
    return bool(value) and not any(bad == value or (bad != '#' and bad in value) for bad in BAD_LEGACY_VALUES)


@app.template_filter('good_url')
def good_url_filter(value):
    """Empty string for missing/dead legacy URLs so templates can fall back to local images."""
    return value.strip() if _usable(value) else ''


@app.template_filter('wa_digits')
def wa_digits_filter(value):
    return whatsapp_digits(value)


def whatsapp_digits(value):
    """'https://wa.me/92300...?text=x' or '+92 300 ...' -> '92300...'"""
    value = (value or '').split('?')[0]
    digits = ''.join(ch for ch in value if ch.isdigit())
    if digits.startswith('0') and len(digits) == 11:  # 03xx -> 923xx
        digits = '92' + digits[1:]
    return digits


def get_site_info(settings=None, content=None):
    if settings is None:
        settings = {s.key: s.value for s in SiteSetting.query.all()}
    if content is None:
        content = {f"{c.section}_{c.key}": c.value for c in EditableContent.query.all()}
    info = {}
    for key, placeholder in SITE_PLACEHOLDERS.items():
        value = settings.get(key)
        if not _usable(value):
            value = next((content.get(k) for k in LEGACY_CONTENT_KEYS.get(key, []) if _usable(content.get(k))), None)
        info[key] = value.strip() if _usable(value) else placeholder
    info['whatsapp_number'] = whatsapp_digits(info['whatsapp']) or SITE_PLACEHOLDERS['whatsapp']
    info['whatsapp_url'] = f"https://wa.me/{info['whatsapp_number']}"
    info['whatsapp_chat_url'] = f"{info['whatsapp_url']}?text={quote(info['whatsapp_text'])}"
    info['phone_href'] = 'tel:+' + whatsapp_digits(info['phone']) if whatsapp_digits(info['phone']) else ''
    try:
        info['return_days'] = max(0, int(float(info['return_days'])))
    except (TypeError, ValueError):
        info['return_days'] = 7
    info['year'] = datetime.now().year
    info['socials'] = [
        (name, icon, info[key]) for name, icon, key in (
            ('Facebook', 'fab fa-facebook-f', 'facebook_url'),
            ('Instagram', 'fab fa-instagram', 'instagram_url'),
            ('TikTok', 'fab fa-tiktok', 'tiktok_url'),
            ('Twitter / X', 'fab fa-twitter', 'twitter_url'),
        ) if info[key]
    ]
    return info


@app.context_processor
def inject_site_info():
    try:
        return dict(site=get_site_info())
    except Exception:
        return dict(site=get_site_info({}, {}))


@app.context_processor
def inject_nav_categories():
    """Category menus for the shared header on every page."""
    try:
        main = Category.query.filter_by(parent_id=None).filter(Category.slug != 'skin-concerns').order_by(Category.id).all()
        parent = Category.query.filter_by(slug='skin-concerns').first()
        concerns = Category.query.filter_by(parent_id=parent.id).order_by(Category.id).all() if parent else []
    except Exception:
        main, concerns = [], []
    return dict(nav_main_categories=main, nav_skin_concerns=concerns)


@app.context_processor
def inject_header_counts():
    """Cart / wishlist badges for the shared header on every page."""
    try:
        cart = get_cart_count()
        wish = len(get_wishlist_ids())
    except Exception:
        cart, wish = 0, 0
    return dict(ul_cart_count=cart, ul_wishlist_count=wish)


@app.context_processor
def inject_admin_badges():
    """'Needs attention' counts shown in the admin sidebar."""
    try:
        if current_user.is_authenticated and current_user.is_admin and request.path.startswith('/admin'):
            return dict(admin_badges={
                'pending_orders': Order.query.filter_by(status='pending').count(),
                'pending_reviews': ProductReview.query.filter_by(is_approved=False).count(),
                'stock_alerts': StockAlert.query.filter_by(notified_at=None).count(),
            })
    except Exception:
        pass
    return dict(admin_badges={'pending_orders': 0, 'pending_reviews': 0, 'stock_alerts': 0})


@app.context_processor
def inject_editable_content():
    content = {}
    all_content = EditableContent.query.all()
    for item in all_content:
        key = f"{item.section}_{item.key}"
        content[key] = item.value
    return dict(content=content)

# ============================================================================
# AUTHENTICATION ROUTES
# ============================================================================

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        data = request.get_json() or {}
        email = (data.get('email') or '').strip()
        password = data.get('password') or ''
        first_name = data.get('first_name')
        last_name = data.get('last_name')

        if not email or '@' not in email:
            return jsonify({'success': False, 'message': 'Please enter a valid email'}), 400
        if len(password) < 6:
            return jsonify({'success': False, 'message': 'Password must be at least 6 characters'}), 400

        if User.query.filter_by(email=email).first():
            return jsonify({'success': False, 'message': 'Email already registered'}), 400
        
        otp_code = generate_otp()
        expires_at = datetime.utcnow() + timedelta(minutes=10)
        
        otp = OTP(email=email, otp_code=otp_code, purpose='registration', expires_at=expires_at)
        db.session.add(otp)
        db.session.commit()
        
        if send_otp_email(email, otp_code, 'registration'):
            session['pending_registration'] = {
                'email': email,
                'password': generate_password_hash(password),
                'first_name': first_name,
                'last_name': last_name
            }
            return jsonify({'success': True, 'message': 'OTP sent to your email', 'requires_otp': True})
        else:
            db.session.delete(otp)
            db.session.commit()
            return jsonify({'success': False, 'message': 'Failed to send OTP. Please try again.'}), 500
    
    cart_count = get_cart_count()
    return render_template('register.html', cart_count=cart_count)

MAX_OTP_ATTEMPTS = 5
_otp_failures = {}
_otp_failures_lock = threading.Lock()

@app.route('/verify-otp', methods=['POST'])
def verify_otp():
    data = request.get_json() or {}
    email = data.get('email')
    otp_code = str(data.get('otp') or '').strip()
    purpose = data.get('purpose', 'registration')
    failure_key = (str(email).lower(), purpose)

    otp = OTP.query.filter_by(
        email=email,
        otp_code=otp_code,
        purpose=purpose,
        is_used=False
    ).filter(OTP.expires_at > datetime.utcnow()).first()

    if not otp:
        # Stop brute-force guessing: after too many wrong codes, burn every
        # pending OTP for this email so a fresh one must be requested.
        with _otp_failures_lock:
            _otp_failures[failure_key] = _otp_failures.get(failure_key, 0) + 1
            too_many = _otp_failures[failure_key] >= MAX_OTP_ATTEMPTS
            if too_many:
                _otp_failures.pop(failure_key, None)
        if too_many:
            OTP.query.filter_by(email=email, purpose=purpose, is_used=False).update({'is_used': True})
            db.session.commit()
            return jsonify({'success': False, 'message': 'Too many wrong attempts. Please request a new OTP.'}), 429
        return jsonify({'success': False, 'message': 'Invalid or expired OTP'}), 400

    with _otp_failures_lock:
        _otp_failures.pop(failure_key, None)
    otp.is_used = True
    db.session.commit()
    
    if purpose == 'registration':
        pending = session.get('pending_registration')
        if not pending or pending['email'] != email:
            return jsonify({'success': False, 'message': 'Session expired. Please register again.'}), 400
        
        user = User(
            email=pending['email'],
            password=pending['password'],
            first_name=pending['first_name'],
            last_name=pending['last_name'],
            is_verified=True
        )
        db.session.add(user)
        db.session.commit()
        
        session.pop('pending_registration', None)
        login_user(user)
        merge_guest_cart_to_user(user.id)
        merge_guest_wishlist_to_user(user.id)
        
        return jsonify({'success': True, 'message': 'Account created successfully!', 'redirect': url_for('index')})
    
    elif purpose == 'password_reset':
        session['reset_email'] = email
        return jsonify({'success': True, 'message': 'OTP verified!', 'redirect': url_for('reset_password_form')})
    
    return jsonify({'success': False, 'message': 'Invalid purpose'}), 400

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        if current_user.is_admin:
            return redirect(url_for('admin_dashboard'))
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        if request.is_json:
            data = request.get_json()
            email = data.get('email')
            password = data.get('password')
            remember = data.get('remember', False)
        else:
            email = request.form.get('email')
            password = request.form.get('password')
            remember = request.form.get('remember', False)
        
        user = User.query.filter_by(email=email).first()

        if not user:
            if request.is_json:
                return jsonify({'success': False, 'message': 'Email not found'}), 401
            flash('Email not found', 'error')
            return redirect(url_for('login'))
        
        if not user.is_verified:
            if request.is_json:
                return jsonify({'success': False, 'message': 'Please verify your email first'}), 401
            flash('Please verify your email first', 'error')
            return redirect(url_for('login'))
        
        if not check_password_hash(user.password, password):
            if request.is_json:
                return jsonify({'success': False, 'message': 'Incorrect password'}), 401
            flash('Incorrect password', 'error')
            return redirect(url_for('login'))
        
        login_user(user, remember=remember)
        
        # ✅ ADD THIS LINE: Merge guest cart into user cart
        merge_guest_cart_to_user(user.id)
        merge_guest_wishlist_to_user(user.id)
        
        if request.is_json:
            next_page = safe_next_url(request.args.get('next'))
            redirect_url = url_for('admin_dashboard') if user.is_admin else (next_page if next_page else url_for('index'))
            return jsonify({'success': True, 'message': 'Login successful!', 'redirect': redirect_url})
        
        flash('Login successful!', 'success')
        next_page = safe_next_url(request.args.get('next'))
        if user.is_admin:
            return redirect(next_page if next_page else url_for('admin_dashboard'))
        return redirect(next_page if next_page else url_for('index'))
    
    cart_count = get_cart_count()  # ✅ UPDATE THIS LINE
    return render_template('login.html', cart_count=cart_count)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'GET':
        cart_count = get_cart_count()
        return render_template('forgot_password.html', cart_count=cart_count)
    
    data = request.get_json()
    email = data.get('email')
    
    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify({'success': False, 'message': 'Email not found'}), 404
    
    otp_code = generate_otp()
    expires_at = datetime.utcnow() + timedelta(minutes=10)
    
    otp = OTP(email=email, otp_code=otp_code, purpose='password_reset', expires_at=expires_at)
    db.session.add(otp)
    db.session.commit()
    
    if send_otp_email(email, otp_code, 'password_reset'):
        return jsonify({'success': True, 'message': 'OTP sent to your email', 'requires_otp': True})
    else:
        db.session.delete(otp)
        db.session.commit()
        return jsonify({'success': False, 'message': 'Failed to send OTP. Please try again.'}), 500

@app.route('/reset-password', methods=['GET', 'POST'])
def reset_password_form():
    if request.method == 'GET':
        if 'reset_email' not in session:
            flash('Please verify your OTP first.', 'error')
            return redirect(url_for('forgot_password'))
        cart_count = get_cart_count()
        return render_template('reset_password.html', cart_count=cart_count)
    
    data = request.get_json() or {}
    new_password = data.get('password') or ''
    if len(new_password) < 6:
        return jsonify({'success': False, 'message': 'Password must be at least 6 characters'}), 400

    email = session.get('reset_email')
    if not email:
        return jsonify({'success': False, 'message': 'Session expired'}), 400
    
    user = User.query.filter_by(email=email).first()
    if not user:
        return jsonify({'success': False, 'message': 'User not found'}), 404
    
    user.password = generate_password_hash(new_password)
    db.session.commit()
    
    session.pop('reset_email', None)
    
    return jsonify({'success': True, 'message': 'Password reset successfully!', 'redirect': url_for('login')})

# ============================================================================
# PUBLIC ROUTES
# ============================================================================

@app.route('/')
def index():
    db.session.expire_all()
    
    hero_slides = HeroSlide.query.filter_by(is_active=True).order_by(HeroSlide.order).all()
    featured_products = Product.query.filter_by(is_featured=True, is_active=True).limit(8).all()
    bestsellers = Product.query.filter_by(is_bestseller=True, is_active=True).limit(6).all()
    routine_images = RoutineImage.query.order_by(RoutineImage.order).all()
    bundles = Bundle.query.filter_by(is_active=True).all()
    reviews = Review.query.filter_by(is_featured=True).all()
    new_arrivals = Product.query.filter_by(is_active=True).limit(6).all()
    bundle_images = BundleImage.query.filter_by(is_active=True).order_by(BundleImage.order).all()  # ADD THIS LINE
    
    main_categories = Category.query.filter_by(parent_id=None).filter(Category.slug != 'skin-concerns').all()
    
    skin_concern_parent = Category.query.filter_by(slug='skin-concerns').first()
    skin_concerns = []
    if skin_concern_parent:
        skin_concerns = Category.query.filter_by(parent_id=skin_concern_parent.id).all()
    
    cart_count = get_cart_count()
    wishlist_count = 0
    if current_user.is_authenticated:
        cart_count = Cart.query.filter_by(user_id=current_user.id).count()
        wishlist_count = Wishlist.query.filter_by(user_id=current_user.id).count()
    
    total_products = Product.query.filter_by(is_active=True).count()
    return render_template('home.html',
                         total_products=total_products,
                         hero_slides=hero_slides,
                         featured_products=featured_products,
                         bestsellers=bestsellers,
                         routine_images=routine_images,
                         bundles=bundles,
                         reviews=reviews,
                         new_arrivals=new_arrivals,
                         bundle_images=bundle_images,  # ADD THIS LINE
                         main_categories=main_categories,
                         skin_concerns=skin_concerns,
                         cart_count=cart_count,
                         wishlist_count=wishlist_count)





@app.route('/collection/<slug>')
def collection(slug):
    db.session.expire_all()
    
    # Try to find the category by slug
    category = Category.query.filter_by(slug=slug).first()
    
    if category:
        # If it's a parent category (Skin Concerns), get all products from child categories
        if category.slug == 'skin-concerns':
            child_categories = Category.query.filter_by(parent_id=category.id).all()
            child_category_ids = [child.id for child in child_categories]
            products = Product.query.filter(
                Product.category_id.in_(child_category_ids),
                Product.is_active == True
            ).all()
        # If it's a child category (skin concern type), get products from that specific category
        elif category.parent_id is not None:
            products = Product.query.filter_by(
                category_id=category.id,
                is_active=True
            ).all()
        # If it's a main category (Facewash, Serum, etc.)
        else:
            products = Product.query.filter_by(
                category_id=category.id,
                is_active=True
            ).all()
        
        page_title = category.name
    else:
        # Handle special collection pages
        if slug == 'skincare':
            products = Product.query.filter_by(is_active=True).all()
            page_title = 'All Skincare Products'
        elif slug == 'bundles':
            # FIXED: Get products from bundles category or filter by is_bundle flag
            bundles_category = Category.query.filter_by(slug='bundles').first()
            if bundles_category:
                products = Product.query.filter_by(
                    category_id=bundles_category.id,
                    is_active=True
                ).all()
            else:
                products = []
            page_title = 'Bundles'
        else:
            # Unknown collection: return a real 404 instead of a duplicate
            # "all products" page under every made-up URL (bad for SEO)
            abort(404)

        # Create a dummy category object for template
        category = type('obj', (object,), {
            'name': page_title,
            'slug': slug,
            'description': f'Browse our {page_title} collection'
        })()
    
    cart_count = get_cart_count()
    wishlist_count = 0
    if current_user.is_authenticated:
        cart_count = Cart.query.filter_by(user_id=current_user.id).count()
        wishlist_count = Wishlist.query.filter_by(user_id=current_user.id).count()
    
    log_action(f"\n📦 Collection: {page_title}")
    log_action(f"   Products found: {len(products)}")
    
    # "Featured" order: featured/best sellers first, then in-stock, then newest
    products = sorted(products, key=lambda p: (not p.is_featured, not p.is_bestseller, not p.in_stock,
                                               -(p.created_at.timestamp() if p.created_at else 0)))
    sold_counts = get_sold_counts([p.id for p in products])

    return render_template('collection.html', 
                         sold_counts=sold_counts,
                         category=category,
                         products=products,
                         page_title=page_title,
                         cart_count=cart_count,
                         wishlist_count=wishlist_count)

def get_sold_counts(product_ids):
    """{product_id: units sold} from non-cancelled orders, for "Best selling" sorting."""
    if not product_ids:
        return {}
    rows = db.session.query(OrderItem.product_id, db.func.sum(OrderItem.quantity)).join(Order).filter(
        OrderItem.product_id.in_(product_ids), Order.status != 'cancelled').group_by(OrderItem.product_id).all()
    return {pid: int(total or 0) for pid, total in rows}


@app.route('/product/<slug>')
def product_detail(slug):
    db.session.expire_all()
    
    product = Product.query.filter_by(slug=slug, is_active=True).first_or_404()
    
    # ✅ ADD THIS LINE: Load additional product images
    product_images = ProductImage.query.filter_by(product_id=product.id).order_by(ProductImage.order).all()
    
    related_products = Product.query.filter(
        Product.category_id == product.category_id,
        Product.id != product.id,
        Product.is_active == True
    ).limit(4).all()
    if len(related_products) < 4:  # top up with featured / best sellers so the section is never empty
        taken = {product.id} | {p.id for p in related_products}
        extra = Product.query.filter(Product.is_active == True, ~Product.id.in_(taken)).order_by(
            Product.is_featured.desc(), Product.is_bestseller.desc(), Product.created_at.desc()).limit(4 - len(related_products)).all()
        related_products += extra
    
    cart_count = get_cart_count()
    if current_user.is_authenticated:
        cart_count = Cart.query.filter_by(user_id=current_user.id).count()

    # Real rating summary from approved reviews only
    rating_row = db.session.query(db.func.avg(ProductReview.rating), db.func.count(ProductReview.id)).filter(
        ProductReview.product_id == product.id, ProductReview.is_approved == True).first()
    avg_rating = float(rating_row[0] or 0)
    review_count = int(rating_row[1] or 0)

    return render_template('product_detail.html',
                         avg_rating=avg_rating,
                         review_count=review_count,
                         product=product,
                         product_images=product_images,  # ✅ ADD THIS LINE
                         related_products=related_products,
                         cart_count=cart_count)

@app.route('/search')
def search():
    db.session.expire_all()
    
    query = request.args.get('q', '')
    min_price = request.args.get('min_price', type=float)
    max_price = request.args.get('max_price', type=float)
    in_stock = request.args.get('in_stock', 'false') == 'true'
    on_sale = request.args.get('on_sale', 'false') == 'true'
    
    products_query = Product.query.filter(Product.is_active == True)
    
    if query:
        products_query = products_query.filter(
            db.or_(
                Product.name.ilike(f'%{query}%'),
                Product.description.ilike(f'%{query}%')
            )
        )
    
    if min_price is not None:
        products_query = products_query.filter(Product.price >= min_price)
    if max_price is not None:
        products_query = products_query.filter(Product.price <= max_price)
    
    if in_stock:
        products_query = products_query.filter(Product.stock_quantity > 0)
    if on_sale:
        products_query = products_query.filter(Product.compare_price != None)
    
    products = products_query.all()
    
    cart_count = get_cart_count()
    if current_user.is_authenticated:
        cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    return render_template('search.html',
                         products=products,
                         query=query,
                         cart_count=cart_count)

# ============================================================================
# API ROUTES FOR CATEGORIES
# ============================================================================

@app.route('/api/categories')
def get_categories():
    """API endpoint to get categories grouped by type"""
    db.session.expire_all()
    
    # Get main categories (no parent)
    main_categories = Category.query.filter_by(parent_id=None).filter(Category.slug != 'skin-concerns').all()
    
    # Get skin concern parent and its children
    skin_concern_parent = Category.query.filter_by(slug='skin-concerns').first()
    skin_concerns = []
    if skin_concern_parent:
        skin_concerns = Category.query.filter_by(parent_id=skin_concern_parent.id).all()
    
    return jsonify({
        'main_categories': [{'id': c.id, 'name': c.name, 'slug': c.slug, 'description': c.description} for c in main_categories],
        'skin_concerns': [{'id': c.id, 'name': c.name, 'slug': c.slug, 'description': c.description} for c in skin_concerns]
    })

# ============================================================================
# STATIC PAGE ROUTES
# ============================================================================

@app.route('/pages/about-us')
def about_us():
    cart_count = get_cart_count()
    if current_user.is_authenticated:
        cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    return render_template('pages/about.html', cart_count=cart_count)

@app.route('/pages/contact')
def contact():
    cart_count = get_cart_count()
    if current_user.is_authenticated:
        cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    return render_template('pages/contact.html', cart_count=cart_count)

@app.route('/pages/shipping')
def shipping():
    cart_count = get_cart_count()
    if current_user.is_authenticated:
        cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    return render_template('pages/shipping.html', cart_count=cart_count)

@app.route('/pages/returns')
def returns():
    cart_count = get_cart_count()
    if current_user.is_authenticated:
        cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    return render_template('pages/returns.html', cart_count=cart_count)


@app.route('/pages/terms')
def terms():
    return render_template('pages/terms.html', cart_count=get_cart_count())


@app.route('/pages/privacy-policy')
def privacy_policy():
    return render_template('pages/privacy.html', cart_count=get_cart_count())


# ============================================================================
# PHONE NUMBERS (Pakistan)
# ============================================================================

def normalize_pk_phone(raw):
    """Return a Pakistani mobile number as '03XXXXXXXXX', or None if invalid.

    Accepts 03001234567, 3001234567, +92 300 1234567, 0092-300-1234567 ...
    """
    digits = ''.join(ch for ch in str(raw or '') if ch.isdigit())
    if digits.startswith('0092'):
        digits = digits[4:]
    elif digits.startswith('92') and len(digits) == 12:
        digits = digits[2:]
    elif digits.startswith('0'):
        digits = digits[1:]
    if len(digits) == 10 and digits.startswith('3'):
        return '0' + digits
    return None


def validate_shipping_form(data):
    """Check checkout details. Returns (clean_data, error_message)."""
    clean = {k: (str(data.get(k) or '')).strip() for k in
             ('first_name', 'last_name', 'address', 'city', 'postal_code', 'country', 'phone', 'email')}
    labels = {'first_name': 'first name', 'last_name': 'last name', 'address': 'address',
              'city': 'city', 'country': 'country', 'phone': 'phone number'}
    for key, label in labels.items():
        if not clean[key]:
            return None, f'Please enter your {label}.'
    limits = {'first_name': 100, 'last_name': 100, 'address': 500, 'city': 100, 'postal_code': 20, 'country': 100, 'email': 150}
    for key, limit in limits.items():
        clean[key] = clean[key][:limit]
    phone = normalize_pk_phone(clean['phone'])
    if not phone:
        return None, 'Please enter a valid Pakistani mobile number, e.g. 0300 1234567.'
    clean['phone'] = phone
    if clean['email'] and not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', clean['email']):
        return None, 'Please enter a valid email address, or leave it empty.'
    return clean, None


# ============================================================================
# ORDER TRACKING (works for guests: order number + phone)
# ============================================================================

ORDER_STATUS_LABELS = {
    'pending': ('Order Received', 'We have received your order and will confirm it shortly.'),
    'processing': ('Processing', 'Your order is confirmed and being packed.'),
    'shipped': ('Shipped', 'Your order is on its way.'),
    'delivered': ('Delivered', 'Your order has been delivered. Enjoy!'),
    'cancelled': ('Cancelled', 'This order was cancelled. Contact us if this is unexpected.'),
}


@app.route('/track-order', methods=['GET', 'POST'])
def track_order():
    order, error = None, None
    order_number = (request.values.get('order_number') or '').strip().upper()
    phone = (request.values.get('phone') or '').strip()
    if order_number or phone:
        normalized = normalize_pk_phone(phone)
        candidate = Order.query.filter_by(order_number=order_number).first() if order_number else None
        if not order_number or not phone:
            error = 'Please enter both your order number and phone number.'
        elif candidate and normalize_pk_phone(candidate.shipping_phone) == normalized and normalized:
            order = candidate
        else:
            error = "We couldn't find an order with that order number and phone number."
    return render_template('track_order.html', order=order, error=error,
                           order_number=order_number, phone=phone,
                           status_labels=ORDER_STATUS_LABELS, cart_count=get_cart_count())


# ============================================================================
# NEWSLETTER
# ============================================================================

@app.route('/api/newsletter/subscribe', methods=['POST'])
def newsletter_subscribe():
    data = request.get_json(silent=True) or {}
    email = (data.get('email') or '').strip().lower()
    if not email or len(email) > 150 or not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        return jsonify({'success': False, 'message': 'Please enter a valid email address.'}), 400
    if NewsletterSubscriber.query.filter_by(email=email).first():
        return jsonify({'success': True, 'message': "You're already subscribed. Thank you!"})
    db.session.add(NewsletterSubscriber(email=email))
    db.session.commit()
    return jsonify({'success': True, 'message': 'Thank you for subscribing!'})


# ============================================================================
# BACK-IN-STOCK ALERTS ("Notify Me" on sold-out products)
# ============================================================================

@app.route('/api/stock-alert', methods=['POST'])
def create_stock_alert():
    data = request.get_json(silent=True) or {}
    try:
        product = db.session.get(Product, int(data.get('product_id')))
    except (TypeError, ValueError):
        product = None
    if not product or not product.is_active:
        return jsonify({'success': False, 'message': 'Product not found.'}), 404
    if product.in_stock:
        return jsonify({'success': False, 'message': 'Good news: this product is in stock now!'}), 400
    email = (data.get('email') or '').strip().lower()[:150]
    phone_raw = (data.get('phone') or '').strip()
    if email and not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        return jsonify({'success': False, 'message': 'Please enter a valid email address.'}), 400
    phone = normalize_pk_phone(phone_raw) if phone_raw else None
    if phone_raw and not phone:
        return jsonify({'success': False, 'message': 'Please enter a valid mobile number, e.g. 0300 1234567.'}), 400
    if not email and not phone:
        return jsonify({'success': False, 'message': 'Please enter your email or WhatsApp number.'}), 400
    existing = StockAlert.query.filter(StockAlert.product_id == product.id, StockAlert.notified_at.is_(None),
                                       db.or_(StockAlert.email == email if email else db.false(),
                                              StockAlert.phone == phone if phone else db.false())).first()
    if not existing:
        db.session.add(StockAlert(product_id=product.id, email=email or None, phone=phone))
        db.session.commit()
    return jsonify({'success': True, 'message': "Thanks! We'll let you know as soon as it's back in stock."})


def notify_back_in_stock(product):
    """Email everyone waiting for this product. Returns how many emails were queued.
    WhatsApp-only requests stay in Admin > Stock Alerts for the shop to message manually."""
    alerts = StockAlert.query.filter_by(product_id=product.id, notified_at=None).all()
    if not alerts:
        return 0
    site_info = get_site_info()
    link = site_base_url() + url_for('product_detail', slug=product.slug)
    sent = 0
    for alert in alerts:
        if not alert.email:
            continue
        body = f"""
        <div style="font-family:Arial,sans-serif;max-width:600px;margin:auto;">
            <h2 style="color:#2E7D32;">{escape(product.name)} is back in stock!</h2>
            <p>You asked us to let you know. It's available again at PKR {product.price:,.0f}.</p>
            <p><a href="{link}" style="background:#66BB6A;color:#fff;padding:10px 20px;border-radius:20px;text-decoration:none;">Shop now</a></p>
            <p style="color:#999;font-size:12px;">{escape(site_info['brand_name'])}</p>
        </div>"""
        send_email_async(alert.email, f"Back in stock: {product.name}", body)
        alert.notified_at = datetime.utcnow()
        sent += 1
    db.session.commit()
    return sent


@app.route('/admin/stock-alerts')
@login_required
@admin_required
def admin_stock_alerts():
    alerts = StockAlert.query.order_by(StockAlert.notified_at.isnot(None), StockAlert.created_at.desc()).all()
    return render_template('admin_stock_alerts.html', alerts=alerts)


@app.route('/api/admin/stock-alerts/<int:alert_id>/done', methods=['POST'])
@login_required
@admin_required
def mark_stock_alert_done(alert_id):
    alert = StockAlert.query.get_or_404(alert_id)
    alert.notified_at = alert.notified_at or datetime.utcnow()
    db.session.commit()
    return jsonify({'success': True})


@app.route('/api/admin/stock-alerts/<int:alert_id>/delete', methods=['POST'])
@login_required
@admin_required
def delete_stock_alert(alert_id):
    db.session.delete(StockAlert.query.get_or_404(alert_id))
    db.session.commit()
    return jsonify({'success': True})


@app.route('/admin/subscribers')
@login_required
@admin_required
def admin_subscribers():
    subscribers = NewsletterSubscriber.query.order_by(NewsletterSubscriber.created_at.desc()).all()
    if request.args.get('format') == 'csv':
        lines = ['email,subscribed_on'] + [f'{s.email},{s.created_at:%Y-%m-%d}' for s in subscribers]
        response = make_response('\n'.join(lines) + '\n')
        response.headers['Content-Type'] = 'text/csv; charset=utf-8'
        response.headers['Content-Disposition'] = 'attachment; filename=newsletter-subscribers.csv'
        return response
    return render_template('admin_subscribers.html', subscribers=subscribers)


@app.route('/api/admin/subscribers/delete/<int:subscriber_id>', methods=['POST'])
@login_required
@admin_required
def delete_subscriber(subscriber_id):
    subscriber = NewsletterSubscriber.query.get_or_404(subscriber_id)
    db.session.delete(subscriber)
    db.session.commit()
    return jsonify({'success': True, 'message': 'Subscriber removed'})

# ============================================================================
# CART ROUTES - FIXED
# ============================================================================
# ============================================================================
# WISHLIST ROUTES
# ============================================================================

# ============================================================================
# WISHLIST ROUTES
# ============================================================================

# ============================================================================
# WISHLIST ROUTES - FIXED VERSION
# ============================================================================

# Add these new routes to your app.py file

# ============================================================================
# GUEST CHECKOUT ROUTES - ADD THESE TO YOUR APP.PY
# ============================================================================

@app.route('/buy-now/<int:product_id>', methods=['POST'])
def buy_now(product_id):
    """Direct buy now - redirects to guest checkout"""
    try:
        data = request.get_json() or {}
        try:
            quantity = int(data.get('quantity', 1))
        except (TypeError, ValueError):
            return jsonify({'success': False, 'message': 'Invalid quantity'}), 400
        if quantity < 1 or quantity > 100:
            return jsonify({'success': False, 'message': 'Invalid quantity'}), 400

        # Get product details
        product = Product.query.get_or_404(product_id)
        if not product.is_active:
            return jsonify({'success': False, 'message': 'Product not available'}), 400

        if product.stock_quantity < quantity:
            return jsonify({
                'success': False,
                'message': 'Insufficient stock'
            }), 400
        
        # Store buy now data in session
        session['buy_now_product'] = {
            'product_id': product_id,
            'quantity': quantity,
            'price': product.price,
            'name': product.name,
            'image_url': product.image_url
        }
        
        return jsonify({
            'success': True,
            'redirect': url_for('guest_checkout')
        })
    
    except Exception as e:
        log_action(f"Error in buy_now: {str(e)}")
        return jsonify({
            'success': False,
            'message': 'An error occurred'
        }), 500


@app.route('/guest-checkout', methods=['GET', 'POST'])
def guest_checkout():
    """Guest checkout page for buy now - WITH SHIPPING COST"""
    
    # Get buy now product from session
    buy_now_data = session.get('buy_now_product')
    
    if not buy_now_data:
        flash('No product selected for checkout', 'error')
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        try:
            data, form_error = validate_shipping_form(request.get_json() or {})
            if form_error:
                return jsonify({'success': False, 'message': form_error}), 400

            # Re-check the product and stock at the moment of ordering
            product = Product.query.get(buy_now_data['product_id'])
            if not product or not product.is_active:
                return jsonify({'success': False, 'message': 'Product is no longer available'}), 400
            if product.stock_quantity < buy_now_data['quantity']:
                return jsonify({'success': False, 'message': f'Only {product.stock_quantity} left in stock for {product.name}'}), 400

            # ✅ GET SHIPPING COST
            shipping_cost = calculate_shipping(buy_now_data['price'] * buy_now_data['quantity'])

            # ✅ Calculate subtotal
            subtotal = buy_now_data['price'] * buy_now_data['quantity']

            # ✅ Calculate total WITH shipping
            total_amount = subtotal + shipping_cost

            order_number = generate_order_number()
            
            # Create guest order (no user_id required)
            order = Order(
                order_number=order_number,
                user_id=None,  # Guest order
                total_amount=total_amount,  # ✅ NOW INCLUDES SHIPPING
                shipping_first_name=data.get('first_name'),
                shipping_last_name=data.get('last_name'),
                shipping_address=data.get('address'),
                shipping_city=data.get('city'),
                shipping_postal_code=data.get('postal_code'),
                shipping_country=data.get('country'),
                shipping_phone=data.get('phone'),
                email=data.get('email') or None,
                payment_method='cod',
                status='pending'
            )
            db.session.add(order)
            db.session.flush()

            # Create order item
            order_item = OrderItem(
                order_id=order.id,
                product_id=buy_now_data['product_id'],
                quantity=buy_now_data['quantity'],
                price=buy_now_data['price'],
                total=subtotal  # This is just the product total
            )
            db.session.add(order_item)

            # Update stock (product was loaded and checked above)
            product.stock_quantity -= buy_now_data['quantity']
            
            db.session.commit()
            notify_admin_new_order(order, [{'name': buy_now_data['name'], 'quantity': buy_now_data['quantity'], 'price': buy_now_data['price'], 'total': subtotal}], subtotal, shipping_cost)
            
            # ✅ UPDATED WHATSAPP MESSAGE WITH SHIPPING
            shipping_text = "FREE" if shipping_cost == 0 else f"PKR {shipping_cost:.2f}"
            
            whatsapp_message = f"""🌸 *New Order from Uplift* 🌸

*Order Number:* {order_number}
*Date:* {datetime.now().strftime('%d %B %Y, %I:%M %p')}
*Order Type:* Guest Checkout

👤 *Customer Details:*
Name: {data.get('first_name')} {data.get('last_name')}
Phone: {data.get('phone')}
Email: {data.get('email', 'Not provided')}

📍 *Shipping Address:*
{data.get('address')}
{data.get('city')}, {data.get('postal_code')}
{data.get('country')}

🛍️ *Order Items:*
• {buy_now_data['name']}
  Qty: {buy_now_data['quantity']} × PKR {buy_now_data['price']:.2f} = PKR {subtotal:.2f}

💰 *Subtotal:* PKR {subtotal:.2f}
🚚 *Shipping:* {shipping_text}
💵 *Total Amount:* PKR {total_amount:.2f}
💳 *Payment Method:* Cash on Delivery

Thank you for shopping with Uplift! 💕"""
            
            # Orders are sent to the business WhatsApp number from Admin > Settings
            whatsapp_number = get_site_info()['whatsapp_number']
            # Encode message
            import urllib.parse
            encoded_message = urllib.parse.quote(whatsapp_message)
            whatsapp_url = f"https://wa.me/{whatsapp_number}?text={encoded_message}"
            
            # ✅ Send confirmation email if provided - WITH SHIPPING COST
            customer_email = data.get('email')
            if customer_email:
                send_guest_order_confirmation_email(
                    customer_email, 
                    order, 
                    [{'name': buy_now_data['name'], 'quantity': buy_now_data['quantity'], 
                      'price': buy_now_data['price'], 'total': subtotal}],
                    subtotal,  # Pass subtotal
                    shipping_cost,  # ✅ ADD SHIPPING COST
                    data
                )
            
            # Clear session
            session.pop('buy_now_product', None)
            
            log_action(f"✅ Guest order {order_number} created successfully (Total: PKR {total_amount:.2f})")
            
            return jsonify({
                'success': True,
                'message': 'Order created successfully!',
                'whatsapp_url': whatsapp_url,
                'order_number': order_number
            })
        
        except Exception as e:
            db.session.rollback()
            log_action(f"Error creating guest order: {str(e)}")
            import traceback
            traceback.print_exc()
            return jsonify({
                'success': False,
                'message': 'Sorry, we could not place your order. Please try again or order on WhatsApp.'
            }), 500
    
    # ✅ GET request - PASS SHIPPING COST TO TEMPLATE
    shipping_cost = calculate_shipping(buy_now_data['price'] * buy_now_data['quantity'])
    cart_count = get_cart_count()
    
    return render_template('guest_checkout.html',
                         buy_now_data=buy_now_data,
                         shipping_cost=shipping_cost,  # ✅ ADD THIS
                         cart_count=cart_count)


def send_guest_order_confirmation_email(to_email, order, order_items, subtotal, shipping_cost, shipping_data):
    """Send order confirmation email to guest customer - WITH SHIPPING COST"""
    site_info = get_site_info()
    subject = f'Order Confirmation - {order.order_number} - Uplift'
    
    items_html = ""
    for item in order_items:
        items_html += f"""
        <tr>
            <td style="padding: 15px; border-bottom: 1px solid #E8F5E9;">
                <strong>{escape(item['name'])}</strong><br>
                <small style="color: #666;">Qty: {item['quantity']}</small>
            </td>
            <td style="padding: 15px; border-bottom: 1px solid #E8F5E9; text-align: right;">
                PKR {item['price']:.2f}
            </td>
            <td style="padding: 15px; border-bottom: 1px solid #E8F5E9; text-align: right;">
                <strong>PKR {item['total']:.2f}</strong>
            </td>
        </tr>
        """
    
    # ✅ Calculate grand total with shipping
    grand_total = subtotal + shipping_cost
    shipping_display = "FREE" if shipping_cost == 0 else f"PKR {shipping_cost:.2f}"
    
    body = f"""
    <html>
        <body style="font-family: Arial, sans-serif; background: linear-gradient(135deg, #E8F5E9 0%, #F1F8E9 100%); padding: 40px; margin: 0;">
            <div style="max-width: 600px; margin: 0 auto; background: white; border-radius: 20px; padding: 40px; box-shadow: 0 10px 30px rgba(129, 199, 132, 0.2);">
                
                <!-- Header -->
                <div style="text-align: center; margin-bottom: 30px;">
                    <h1 style="color: #81C784; margin: 0; font-size: 32px;">✨ Thank You! ✨</h1>
                    <p style="color: #666; font-size: 16px; margin-top: 10px;">Your order has been received</p>
                </div>
                
                <!-- Success Message -->
                <div style="background: linear-gradient(135deg, #E8F5E9 0%, #F1F8E9 100%); padding: 20px; border-radius: 10px; margin-bottom: 30px; border-left: 4px solid #81C784;">
                    <p style="font-size: 16px; color: #2E7D32; margin: 0; line-height: 1.6;">
                        <strong>✔ Order Confirmed!</strong><br>
                        We've received your order and will contact you shortly via WhatsApp to confirm the delivery details.
                    </p>
                </div>

                <!-- Order Details -->
                <h2 style="color: #81C784; font-size: 20px; margin-top: 30px; border-bottom: 2px solid #E8F5E9; padding-bottom: 10px;">📋 Order Details</h2>
                <table style="width: 100%; margin-bottom: 20px; border-collapse: collapse;">
                    <tr>
                        <td style="padding: 10px 0; color: #666; width: 50%;">Order Number:</td>
                        <td style="padding: 10px 0; text-align: right;"><strong style="color: #81C784;">{order.order_number}</strong></td>
                    </tr>
                    <tr>
                        <td style="padding: 10px 0; color: #666;">Order Date:</td>
                        <td style="padding: 10px 0; text-align: right;"><strong>{order.created_at.strftime('%d %B %Y, %I:%M %p')}</strong></td>
                    </tr>
                    <tr>
                        <td style="padding: 10px 0; color: #666;">Payment Method:</td>
                        <td style="padding: 10px 0; text-align: right;"><strong style="color: #4CAF50;">💵 Cash on Delivery</strong></td>
                    </tr>
                </table>

                <!-- Shipping Address -->
                <h2 style="color: #81C784; font-size: 20px; margin-top: 30px; border-bottom: 2px solid #E8F5E9; padding-bottom: 10px;">📍 Shipping Address</h2>
                <div style="background: #F9FFF9; padding: 20px; border-radius: 8px; margin-bottom: 30px; border: 1px solid #E8F5E9;">
                    <p style="margin: 5px 0; font-size: 16px;"><strong style="color: #333;">{escape(shipping_data.get('first_name') or '')} {escape(shipping_data.get('last_name') or '')}</strong></p>
                    <p style="margin: 5px 0; color: #666; font-size: 14px;">📞 {escape(shipping_data.get('phone') or '')}</p>
                    <p style="margin: 10px 0 5px 0; color: #666; font-size: 14px;">{escape(shipping_data.get('address') or '')}</p>
                    <p style="margin: 5px 0; color: #666; font-size: 14px;">{escape(shipping_data.get('city') or '')}, {escape(shipping_data.get('postal_code') or '')}</p>
                    <p style="margin: 5px 0; color: #666; font-size: 14px;">{escape(shipping_data.get('country') or '')}</p>
                </div>

                <!-- Order Items -->
                <h2 style="color: #81C784; font-size: 20px; margin-top: 30px; border-bottom: 2px solid #E8F5E9; padding-bottom: 10px;">🛍️ Order Items</h2>
                <table style="width: 100%; border-collapse: collapse; margin-bottom: 30px;">
                    <thead>
                        <tr style="background: linear-gradient(135deg, #E8F5E9 0%, #F1F8E9 100%);">
                            <th style="padding: 15px; text-align: left; font-size: 14px; color: #666;">Product</th>
                            <th style="padding: 15px; text-align: right; font-size: 14px; color: #666;">Price</th>
                            <th style="padding: 15px; text-align: right; font-size: 14px; color: #666;">Total</th>
                        </tr>
                    </thead>
                    <tbody>
                        {items_html}
                        <tr>
                            <td colspan="2" style="padding: 15px; text-align: right; font-size: 16px; color: #666;">
                                <strong>Subtotal:</strong>
                            </td>
                            <td style="padding: 15px; text-align: right; font-size: 16px; color: #333;">
                                <strong>PKR {subtotal:.2f}</strong>
                            </td>
                        </tr>
                        <tr>
                            <td colspan="2" style="padding: 15px; text-align: right; font-size: 16px; color: #666;">
                                <strong>Shipping:</strong>
                            </td>
                            <td style="padding: 15px; text-align: right; font-size: 16px; color: #333;">
                                <strong>{shipping_display}</strong>
                            </td>
                        </tr>
                        <tr style="background: linear-gradient(135deg, #E8F5E9 0%, #F1F8E9 100%);">
                            <td colspan="2" style="padding: 20px 15px; text-align: right; font-size: 18px; color: #81C784;">
                                <strong>Grand Total:</strong>
                            </td>
                            <td style="padding: 20px 15px; text-align: right; font-size: 20px; color: #81C784;">
                                <strong>PKR {grand_total:.2f}</strong>
                            </td>
                        </tr>
                    </tbody>
                </table>

                <!-- Contact Info -->
                <div style="background: linear-gradient(135deg, #E3F2FD 0%, #F1F8E9 100%); padding: 25px; border-radius: 10px; text-align: center; margin-top: 30px; border: 1px solid #90CAF9;">
                    <p style="margin: 0 0 15px 0; color: #333; font-size: 16px;">
                        <strong>💬 Questions about your order?</strong>
                    </p>
                    <p style="margin: 5px 0; color: #666; font-size: 14px;">
                        📱 WhatsApp: <a href="{site_info['whatsapp_url']}" style="color: #25D366; text-decoration: none; font-weight: bold;">{escape(site_info['phone'])}</a>
                    </p>
                    <p style="margin: 5px 0; color: #666; font-size: 14px;">
                        📧 Email: <a href="mailto:{escape(site_info['email'])}" style="color: #81C784; text-decoration: none;">{escape(site_info['email'])}</a>
                    </p>
                </div>

                <!-- What's Next -->
                <div style="background: #F9FFF9; padding: 20px; border-radius: 10px; margin-top: 25px; border-left: 4px solid #81C784;">
                    <h3 style="color: #81C784; margin: 0 0 10px 0; font-size: 16px;">📦 What happens next?</h3>
                    <ol style="color: #666; font-size: 14px; line-height: 1.8; margin: 0; padding-left: 20px;">
                        <li>We'll contact you on WhatsApp to confirm your order</li>
                        <li>Your order will be carefully prepared and packed</li>
                        <li>We'll ship it to your address</li>
                        <li>Pay cash when you receive your order</li>
                    </ol>
                </div>

                <!-- Footer -->
                <hr style="border: none; border-top: 2px solid #E8F5E9; margin: 40px 0 20px 0;">
                <p style="font-size: 12px; color: #999; text-align: center; margin: 10px 0;">
                    This is an automated email. Please do not reply to this message.
                </p>
                <p style="font-size: 12px; color: #999; text-align: center; margin: 10px 0;">
                    © 2024 Uplift. All rights reserved.
                </p>
                <p style="font-size: 11px; color: #CCC; text-align: center; margin: 10px 0;">
                    Designed & Developed By Details Looped
                </p>
            </div>
        </body>
    </html>
    """
    
    try:
        send_email_async(to_email, subject, body)
        log_action(f"✅ Guest order confirmation email sent to {to_email}")
        return True
    except Exception as e:
        log_action(f"❌ Failed to send confirmation email: {str(e)}")
        return False




# ============================================================================
# WISHLIST (works for guests too: stored in the session, merged on login)
# ============================================================================

def get_wishlist_ids():
    if current_user.is_authenticated:
        return [w.product_id for w in Wishlist.query.filter_by(user_id=current_user.id).order_by(Wishlist.created_at.desc()).all()]
    return [int(i) for i in session.get('guest_wishlist', [])]


def merge_guest_wishlist_to_user(user_id):
    for product_id in session.pop('guest_wishlist', []) or []:
        if db.session.get(Product, product_id) and not Wishlist.query.filter_by(user_id=user_id, product_id=product_id).first():
            db.session.add(Wishlist(user_id=user_id, product_id=product_id))
    db.session.commit()


def _wishlist_product_from_request():
    data = request.get_json(silent=True) or {}
    try:
        product_id = int(data.get('product_id'))
    except (TypeError, ValueError):
        return None, (jsonify({'success': False, 'message': 'Invalid product'}), 400)
    product = db.session.get(Product, product_id)
    if not product:
        return None, (jsonify({'success': False, 'message': 'Product not found'}), 404)
    return product, None


@app.route('/wishlist')
def wishlist():
    """Wishlist page for logged-in customers and guests."""
    items = []
    for product_id in get_wishlist_ids():
        product = db.session.get(Product, product_id)
        if product and product.is_active:
            items.append(type('WishlistItem', (object,), {'product': product, 'product_id': product.id})())
    return render_template('wishlist.html', wishlist_items=items,
                           cart_count=get_cart_count(), wishlist_count=len(items))


@app.route('/api/wishlist/add', methods=['POST'])
def add_to_wishlist():
    product, error = _wishlist_product_from_request()
    if error:
        return error
    if current_user.is_authenticated:
        if not Wishlist.query.filter_by(user_id=current_user.id, product_id=product.id).first():
            db.session.add(Wishlist(user_id=current_user.id, product_id=product.id))
            db.session.commit()
    else:
        ids = [int(i) for i in session.get('guest_wishlist', [])]
        if product.id not in ids:
            ids.insert(0, product.id)
        session['guest_wishlist'] = ids[:100]
        session.modified = True
    return jsonify({'success': True, 'message': 'Added to wishlist', 'action': 'added',
                    'wishlist_count': len(get_wishlist_ids())})


@app.route('/api/wishlist/remove', methods=['POST'])
def remove_from_wishlist():
    product, error = _wishlist_product_from_request()
    if error:
        return error
    if current_user.is_authenticated:
        Wishlist.query.filter_by(user_id=current_user.id, product_id=product.id).delete()
        db.session.commit()
    else:
        session['guest_wishlist'] = [i for i in session.get('guest_wishlist', []) if int(i) != product.id]
        session.modified = True
    return jsonify({'success': True, 'message': 'Removed from wishlist', 'action': 'removed',
                    'wishlist_count': len(get_wishlist_ids())})


@app.route('/api/wishlist/check/<int:product_id>')
def check_wishlist(product_id):
    return jsonify({'in_wishlist': product_id in get_wishlist_ids()})


@app.route('/api/wishlist/ids')
def wishlist_ids_api():
    return jsonify({'ids': get_wishlist_ids()})


@app.route('/api/wishlist/count')
def wishlist_count_api():
    return jsonify({'count': len(get_wishlist_ids())})

# ============================================================================
# CART ROUTES - UPDATED FOR GUEST SUPPORT
# ============================================================================

# ============================================================================
# CART ROUTES - FIXED FOR GUEST AND LOGGED-IN USERS
# ============================================================================

@app.route('/cart')
def cart():
    """Cart page - works for both guests and logged-in users"""
    cart_items = get_cart_items()
    cart_total = sum(item.product.price * item.quantity for item in cart_items)
    cart_count = len(cart_items)
    
    # ✅ ADD THIS LINE - Get shipping cost
    shipping_cost = calculate_shipping(cart_total)
    
    return render_template('cart.html',
                         cart_items=cart_items,
                         cart_total=cart_total,
                         shipping_cost=shipping_cost,  # ✅ ADD THIS
                         cart_count=cart_count)

@app.route('/cart/add/<int:product_id>', methods=['POST'])
@app.route('/api/cart/add', methods=['POST'])
def add_to_cart(product_id=None):
    """Add product to cart - works for both guests and logged-in users"""
    
    try:
        # Handle both URL pattern and JSON API
        if product_id is None:
            data = request.get_json() or {}
            product_id = data.get('product_id')
            quantity = data.get('quantity', 1)
        else:
            data = request.get_json() or {}
            quantity = data.get('quantity', 1)
        
        # Validate product_id
        if not product_id:
            return jsonify({'success': False, 'message': 'Product ID required'}), 400
        
        # Convert quantity to int
        try:
            quantity = int(quantity)
            if quantity <= 0:
                quantity = 1
        except (TypeError, ValueError):
            quantity = 1
        
        # Get product
        product = Product.query.get(product_id)
        if not product:
            return jsonify({'success': False, 'message': 'Product not found'}), 404
        
        # Check if product is active
        if not product.is_active:
            return jsonify({'success': False, 'message': 'Product not available'}), 400
        
        # Sold-out products can't be added (customers can ask to be notified instead)
        if not product.in_stock:
            return jsonify({'success': False, 'message': 'Sorry, this product is sold out.'}), 400
        if product.stock_quantity < quantity:
            quantity = product.stock_quantity
        
        # Add to cart based on user authentication
        if current_user.is_authenticated:
            # Logged-in user: add to database
            cart_item = Cart.query.filter_by(
                user_id=current_user.id,
                product_id=product_id
            ).first()
            
            if cart_item:
                # Update existing cart item
                cart_item.quantity += quantity
            else:
                # Create new cart item
                cart_item = Cart(
                    user_id=current_user.id,
                    product_id=product_id,
                    quantity=quantity
                )
                db.session.add(cart_item)
            
            db.session.commit()
            log_action(f"✓ Product {product_id} added to cart for user {current_user.id}")
        else:
            # Guest: add to session
            add_to_guest_cart(product_id, quantity)
            log_action(f"✓ Product {product_id} added to guest cart")
        
        cart_count = get_cart_count()
        
        return jsonify({
            'success': True,
            'message': 'Product added to cart',
            'cart_count': cart_count
        })
    
    except Exception as e:
        log_action(f"✗ Error adding to cart: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({
            'success': False,
            'message': 'Failed to add product to cart'
        }), 500

@app.route('/api/cart/update', methods=['POST'])
def update_cart():
    """Update cart quantity - works for both guests and logged-in users"""
    try:
        data = request.get_json()
        item_id = data.get('item_id')
        quantity = int(data.get('quantity', 1))
        
        if current_user.is_authenticated:
            # Logged-in user: update database
            cart_item = Cart.query.get(item_id)
            if not cart_item or cart_item.user_id != current_user.id:
                return jsonify({'success': False, 'message': 'Cart item not found'}), 404
            
            if quantity <= 0:
                db.session.delete(cart_item)
            else:
                cart_item.quantity = quantity
            
            db.session.commit()
        else:
            # Guest: update session (item_id format: "guest_123")
            try:
                product_id = int(item_id.replace('guest_', ''))
                update_guest_cart_quantity(product_id, quantity)
            except:
                return jsonify({'success': False, 'message': 'Invalid item'}), 400
        
        return jsonify({'success': True, 'message': 'Cart updated'})
    
    except Exception as e:
        log_action(f"✗ Error updating cart: {str(e)}")
        return jsonify({'success': False, 'message': 'Failed to update cart'}), 500

@app.route('/api/cart/remove', methods=['POST'])
def remove_from_cart():
    """Remove item from cart - works for both guests and logged-in users"""
    try:
        data = request.get_json()
        item_id = data.get('item_id')
        
        if current_user.is_authenticated:
            # Logged-in user: remove from database
            cart_item = Cart.query.get(item_id)
            if not cart_item or cart_item.user_id != current_user.id:
                return jsonify({'success': False, 'message': 'Cart item not found'}), 404
            
            db.session.delete(cart_item)
            db.session.commit()
        else:
            # Guest: remove from session
            try:
                product_id = int(item_id.replace('guest_', ''))
                remove_from_guest_cart(product_id)
            except:
                return jsonify({'success': False, 'message': 'Invalid item'}), 400
        
        return jsonify({'success': True, 'message': 'Item removed from cart'})
    
    except Exception as e:
        log_action(f"✗ Error removing from cart: {str(e)}")
        return jsonify({'success': False, 'message': 'Failed to remove item'}), 500

@app.route('/api/cart/count')
def cart_count_api():
    """Get cart count - works for both guests and logged-in users"""
    count = get_cart_count()
    return jsonify({'count': count})
# ============================================================================
# CHECKOUT ROUTES - WHATSAPP INTEGRATION
# ============================================================================

# ============================================================================
# CHECKOUT ROUTES - UPDATED FOR GUEST SUPPORT
# ============================================================================
# =================================================================
# UPDATE SHIPPING COST SETTINGS
# =================================================================

@app.route('/admin/shipping-settings', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_shipping_settings():
    """Manage shipping cost"""
    if request.method == 'POST':
        data = request.get_json()
        shipping_cost = data.get('shipping_cost', '0')
        
        # Save shipping cost to site settings
        setting = SiteSetting.query.filter_by(key='shipping_cost').first()
        if setting:
            setting.value = str(shipping_cost)
        else:
            setting = SiteSetting(key='shipping_cost', value=str(shipping_cost))
            db.session.add(setting)
        
        db.session.commit()
        log_action(f"✅ Shipping cost updated to PKR {shipping_cost}")
        return jsonify({'success': True, 'message': 'Shipping cost updated successfully'})
    
    # GET request - return current shipping cost
    setting = SiteSetting.query.filter_by(key='shipping_cost').first()
    shipping_cost = float(setting.value) if setting else 0
    
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    return render_template('shipping_settings.html',
                         shipping_cost=shipping_cost,
                         cart_count=cart_count)


# =================================================================
# HELPER FUNCTION - GET SHIPPING COST
# =================================================================

def get_shipping_cost():
    """Get configured shipping cost from settings"""
    setting = SiteSetting.query.filter_by(key='shipping_cost').first()
    try:
        return float(setting.value) if setting and setting.value else 0.0
    except (TypeError, ValueError):
        return 0.0


DEFAULT_FREE_SHIPPING_THRESHOLD = 3000.0


def get_free_shipping_config():
    """Free-shipping offer as set in Admin > Settings.

    Returns (enabled, threshold). The offer is ON by default so existing sites
    keep advertising it; admin can switch it off or change the amount.
    """
    rows = {s.key: s.value for s in SiteSetting.query.filter(
        SiteSetting.key.in_(['free_shipping_enabled', 'free_shipping_threshold'])).all()}
    enabled = (rows.get('free_shipping_enabled') or 'on').strip().lower() in ('on', '1', 'true', 'yes')
    try:
        threshold = float(rows.get('free_shipping_threshold') or DEFAULT_FREE_SHIPPING_THRESHOLD)
    except (TypeError, ValueError):
        threshold = DEFAULT_FREE_SHIPPING_THRESHOLD
    if threshold <= 0:
        enabled = False
    return enabled, threshold


def calculate_shipping(subtotal):
    """Shipping charged for an order: free when the offer is on and the subtotal reaches the threshold."""
    enabled, threshold = get_free_shipping_config()
    if enabled and subtotal >= threshold:
        return 0.0
    return get_shipping_cost()


@app.context_processor
def inject_free_shipping():
    try:
        enabled, threshold = get_free_shipping_config()
        standard_cost = get_shipping_cost()
    except Exception:
        enabled, threshold, standard_cost = False, DEFAULT_FREE_SHIPPING_THRESHOLD, 0.0
    amount = f"{threshold:,.0f}"
    return dict(free_shipping={
        'enabled': enabled,
        'threshold': threshold,
        'amount': amount,
        'standard_cost': standard_cost,
        'text': f'Free Shipping on Orders Over PKR {amount}',
    })


DISCOUNT_STYLES = {
    'percent_off': '{pct}% OFF',
    'save_percent': 'Save {pct}%',
    'save_amount': 'Save Rs. {amount}',
    'flat_off': 'Flat {pct}% OFF',
}


@app.context_processor
def inject_discount_label():
    """discount_label(price, compare_price) -> e.g. "18% OFF", style chosen in Admin > Settings."""
    try:
        style = (SiteSetting.query.filter_by(key='discount_style').first() or SiteSetting(value='percent_off')).value
    except Exception:
        style = 'percent_off'
    template = DISCOUNT_STYLES.get(style or 'percent_off', DISCOUNT_STYLES['percent_off'])

    def discount_label(price, compare_price):
        if not compare_price or price is None or compare_price <= price:
            return ''
        pct = int(round((compare_price - price) / compare_price * 100))
        return template.format(pct=pct, amount=f"{compare_price - price:,.0f}")
    return dict(discount_label=discount_label, discount_style=style or 'percent_off')


def generate_order_number():
    """Unique order number, e.g. UPL20260101123045A1B2 (safe for two orders in the same second)"""
    return f"UPL{datetime.now().strftime('%Y%m%d%H%M%S')}{secrets.token_hex(2).upper()}"
# =================================================================
# UPDATED CHECKOUT ROUTE WITH SHIPPING COST
# =================================================================

@app.route('/checkout', methods=['GET', 'POST'])
def checkout():
    """Checkout - works for both guests and logged-in users with shipping cost"""
    cart_items = get_cart_items()
    
    if not cart_items:
        flash('Your cart is empty', 'info')
        return redirect(url_for('cart'))
    
    if request.method == 'POST':
        data, form_error = validate_shipping_form(request.get_json() or {})
        if form_error:
            return jsonify({'success': False, 'message': form_error}), 400
        if current_user.is_authenticated and not data['email']:
            data['email'] = current_user.email

        # Make sure every item is still available and in stock
        for item in cart_items:
            if item.quantity < 1:
                return jsonify({'success': False, 'message': f'Invalid quantity for {item.product.name}'}), 400
            if not item.product.is_active:
                return jsonify({'success': False, 'message': f'{item.product.name} is no longer available. Please remove it from your cart.'}), 400
            if item.product.stock_quantity < item.quantity:
                return jsonify({'success': False, 'message': f'Only {item.product.stock_quantity} left in stock for {item.product.name}. Please update your cart.'}), 400

        cart_total = sum(item.product.price * item.quantity for item in cart_items)

        # ✅ GET SHIPPING COST
        shipping_cost = calculate_shipping(cart_total)

        # ✅ CALCULATE TOTAL WITH SHIPPING
        total_amount = cart_total + shipping_cost

        order_number = generate_order_number()
        
        # Create order with updated total including shipping
        order = Order(
            order_number=order_number,
            user_id=current_user.id if current_user.is_authenticated else None,
            total_amount=total_amount,  # ✅ NOW INCLUDES SHIPPING
            shipping_first_name=data.get('first_name'),
            shipping_last_name=data.get('last_name'),
            shipping_address=data.get('address'),
            shipping_city=data.get('city'),
            shipping_postal_code=data.get('postal_code'),
            shipping_country=data.get('country'),
            shipping_phone=data.get('phone'),
            email=data.get('email') or None,
            payment_method='cod',
            status='pending'
        )
        db.session.add(order)
        db.session.flush()
        
        # Create order items
        order_items_list = []
        for cart_item in cart_items:
            order_item = OrderItem(
                order_id=order.id,
                product_id=cart_item.product_id,
                quantity=cart_item.quantity,
                price=cart_item.product.price,
                total=cart_item.product.price * cart_item.quantity
            )
            db.session.add(order_item)
            
            # Update stock
            cart_item.product.stock_quantity -= cart_item.quantity
            
            order_items_list.append({
                'name': cart_item.product.name,
                'quantity': cart_item.quantity,
                'price': cart_item.product.price,
                'total': cart_item.product.price * cart_item.quantity
            })
        
        db.session.commit()
        notify_admin_new_order(order, order_items_list, cart_total, shipping_cost)
        
        # ✅ UPDATED WHATSAPP MESSAGE WITH SHIPPING
        customer_email = current_user.email if current_user.is_authenticated else data.get('email', 'Guest')
        whatsapp_message = f"""🌸 *New Order from Uplift* 🌸

*Order Number:* {order_number}
*Date:* {datetime.now().strftime('%d %B %Y, %I:%M %p')}
*Order Type:* {'Registered User' if current_user.is_authenticated else 'Guest Checkout'}

👤 *Customer Details:*
Name: {data.get('first_name')} {data.get('last_name')}
Phone: {data.get('phone')}
Email: {customer_email}

📍 *Shipping Address:*
{data.get('address')}
{data.get('city')}, {data.get('postal_code')}
{data.get('country')}

🛍️ *Order Items:*
"""
        
        for item in order_items_list:
            whatsapp_message += f"\n• {item['name']}\n  Qty: {item['quantity']} × PKR {item['price']:.2f} = PKR {item['total']:.2f}"
        
        # ✅ SHOW SHIPPING IN WHATSAPP MESSAGE
        shipping_text = "FREE" if shipping_cost == 0 else f"PKR {shipping_cost:.2f}"
        whatsapp_message += f"""

💰 *Subtotal:* PKR {cart_total:.2f}
🚚 *Shipping:* {shipping_text}
💵 *Total Amount:* PKR {total_amount:.2f}
💳 *Payment Method:* Cash on Delivery

Thank you for shopping with Uplift! 💕"""
        
        # Orders are sent to the business WhatsApp number from Admin > Settings
        whatsapp_number = get_site_info()['whatsapp_number']
        import urllib.parse
        encoded_message = urllib.parse.quote(whatsapp_message)
        whatsapp_url = f"https://wa.me/{whatsapp_number}?text={encoded_message}"
        
        # ✅ SEND CONFIRMATION EMAIL WITH SHIPPING
        if current_user.is_authenticated:
            send_order_confirmation_email(current_user.email, order, order_items_list, cart_total, shipping_cost, data)
        elif data.get('email'):
            send_order_confirmation_email(data.get('email'), order, order_items_list, cart_total, shipping_cost, data)
        
        # Clear cart
        if current_user.is_authenticated:
            Cart.query.filter_by(user_id=current_user.id).delete()
            db.session.commit()
        else:
            clear_guest_cart()
        
        log_action(f"✅ Order {order_number} created successfully (Total: PKR {total_amount:.2f})")
        
        return jsonify({
            'success': True,
            'message': 'Order created successfully!',
            'whatsapp_url': whatsapp_url,
            'order_number': order_number
        })
    
    # ✅ GET REQUEST - PASS SHIPPING COST TO TEMPLATE
    cart_total = sum(item.product.price * item.quantity for item in cart_items)
    shipping_cost = calculate_shipping(cart_total)
    cart_count = len(cart_items)
    
    return render_template('checkout.html',
                         cart_items=cart_items,
                         cart_total=cart_total,
                         shipping_cost=shipping_cost,  # ✅ PASS TO TEMPLATE
                         cart_count=cart_count)


# =================================================================
# UPDATED EMAIL FUNCTION WITH SHIPPING COST
# =================================================================

def send_order_confirmation_email(to_email, order, order_items, cart_total, shipping_cost, shipping_data):
    """Send order confirmation email to customer - NOW WITH SHIPPING COST"""
    site_info = get_site_info()
    subject = f'Order Confirmation - {order.order_number} - Uplift'
    
    items_html = ""
    for item in order_items:
        items_html += f"""
        <tr>
            <td style="padding: 15px; border-bottom: 1px solid #FFE5F0;">
                <strong>{escape(item['name'])}</strong><br>
                <small style="color: #666;">Qty: {item['quantity']}</small>
            </td>
            <td style="padding: 15px; border-bottom: 1px solid #FFE5F0; text-align: right;">
                PKR {item['price']:.2f}
            </td>
            <td style="padding: 15px; border-bottom: 1px solid #FFE5F0; text-align: right;">
                <strong>PKR {item['total']:.2f}</strong>
            </td>
        </tr>
        """
    
    # ✅ CALCULATE GRAND TOTAL WITH SHIPPING
    grand_total = cart_total + shipping_cost
    shipping_display = "FREE" if shipping_cost == 0 else f"PKR {shipping_cost:.2f}"
    
    body = f"""
    <html>
        <body style="font-family: Arial, sans-serif; background: linear-gradient(135deg, #FFE5F0 0%, #FFF5F9 100%); padding: 40px; margin: 0;">
            <div style="max-width: 600px; margin: 0 auto; background: white; border-radius: 20px; padding: 40px; box-shadow: 0 10px 30px rgba(255, 105, 180, 0.2);">
                
                <!-- Header -->
                <div style="text-align: center; margin-bottom: 30px;">
                    <h1 style="color: #FF69B4; margin: 0; font-size: 32px;">✨ Thank You! ✨</h1>
                    <p style="color: #666; font-size: 16px; margin-top: 10px;">Your order has been received</p>
                </div>
                
                <!-- Success Message -->
                <div style="background: linear-gradient(135deg, #E8F5E9 0%, #F1F8E9 100%); padding: 20px; border-radius: 10px; margin-bottom: 30px; border-left: 4px solid #4CAF50;">
                    <p style="font-size: 16px; color: #2E7D32; margin: 0; line-height: 1.6;">
                        <strong>✓ Order Confirmed!</strong><br>
                        We've received your order and will contact you shortly via WhatsApp to confirm the delivery details.
                    </p>
                </div>

                <!-- Order Details -->
                <h2 style="color: #FF69B4; font-size: 20px; margin-top: 30px; border-bottom: 2px solid #FFE5F0; padding-bottom: 10px;">📋 Order Details</h2>
                <table style="width: 100%; margin-bottom: 20px; border-collapse: collapse;">
                    <tr>
                        <td style="padding: 10px 0; color: #666; width: 50%;">Order Number:</td>
                        <td style="padding: 10px 0; text-align: right;"><strong style="color: #FF69B4;">{order.order_number}</strong></td>
                    </tr>
                    <tr>
                        <td style="padding: 10px 0; color: #666;">Order Date:</td>
                        <td style="padding: 10px 0; text-align: right;"><strong>{order.created_at.strftime('%d %B %Y, %I:%M %p')}</strong></td>
                    </tr>
                    <tr>
                        <td style="padding: 10px 0; color: #666;">Payment Method:</td>
                        <td style="padding: 10px 0; text-align: right;"><strong style="color: #4CAF50;">💵 Cash on Delivery</strong></td>
                    </tr>
                </table>

                <!-- Shipping Address -->
                <h2 style="color: #FF69B4; font-size: 20px; margin-top: 30px; border-bottom: 2px solid #FFE5F0; padding-bottom: 10px;">📍 Shipping Address</h2>
                <div style="background: #FFF9FC; padding: 20px; border-radius: 8px; margin-bottom: 30px; border: 1px solid #FFE5F0;">
                    <p style="margin: 5px 0; font-size: 16px;"><strong style="color: #333;">{escape(shipping_data.get('first_name') or '')} {escape(shipping_data.get('last_name') or '')}</strong></p>
                    <p style="margin: 5px 0; color: #666; font-size: 14px;">📞 {escape(shipping_data.get('phone') or '')}</p>
                    <p style="margin: 10px 0 5px 0; color: #666; font-size: 14px;">{escape(shipping_data.get('address') or '')}</p>
                    <p style="margin: 5px 0; color: #666; font-size: 14px;">{escape(shipping_data.get('city') or '')}, {escape(shipping_data.get('postal_code') or '')}</p>
                    <p style="margin: 5px 0; color: #666; font-size: 14px;">{escape(shipping_data.get('country') or '')}</p>
                </div>

                <!-- Order Items -->
                <h2 style="color: #FF69B4; font-size: 20px; margin-top: 30px; border-bottom: 2px solid #FFE5F0; padding-bottom: 10px;">🛍️ Order Items</h2>
                <table style="width: 100%; border-collapse: collapse; margin-bottom: 30px;">
                    <thead>
                        <tr style="background: linear-gradient(135deg, #FFE5F0 0%, #FFF5F9 100%);">
                            <th style="padding: 15px; text-align: left; font-size: 14px; color: #666;">Product</th>
                            <th style="padding: 15px; text-align: right; font-size: 14px; color: #666;">Price</th>
                            <th style="padding: 15px; text-align: right; font-size: 14px; color: #666;">Total</th>
                        </tr>
                    </thead>
                    <tbody>
                        {items_html}
                        <tr>
                            <td colspan="2" style="padding: 15px; text-align: right; font-size: 16px; color: #666;">
                                <strong>Subtotal:</strong>
                            </td>
                            <td style="padding: 15px; text-align: right; font-size: 16px; color: #333;">
                                <strong>PKR {cart_total:.2f}</strong>
                            </td>
                        </tr>
                        <tr>
                            <td colspan="2" style="padding: 15px; text-align: right; font-size: 16px; color: #666;">
                                <strong>Shipping:</strong>
                            </td>
                            <td style="padding: 15px; text-align: right; font-size: 16px; color: #333;">
                                <strong>{shipping_display}</strong>
                            </td>
                        </tr>
                        <tr style="background: linear-gradient(135deg, #FFE5F0 0%, #FFF5F9 100%);">
                            <td colspan="2" style="padding: 20px 15px; text-align: right; font-size: 18px; color: #FF69B4;">
                                <strong>Grand Total:</strong>
                            </td>
                            <td style="padding: 20px 15px; text-align: right; font-size: 20px; color: #FF69B4;">
                                <strong>PKR {grand_total:.2f}</strong>
                            </td>
                        </tr>
                    </tbody>
                </table>

                <!-- Contact Info -->
                <div style="background: linear-gradient(135deg, #E3F2FD 0%, #F1F8E9 100%); padding: 25px; border-radius: 10px; text-align: center; margin-top: 30px; border: 1px solid #90CAF9;">
                    <p style="margin: 0 0 15px 0; color: #333; font-size: 16px;">
                        <strong>💬 Questions about your order?</strong>
                    </p>
                    <p style="margin: 5px 0; color: #666; font-size: 14px;">
                        📱 WhatsApp: <a href="{site_info['whatsapp_url']}" style="color: #25D366; text-decoration: none; font-weight: bold;">{escape(site_info['phone'])}</a>
                    </p>
                    <p style="margin: 5px 0; color: #666; font-size: 14px;">
                        📧 Email: <a href="mailto:{escape(site_info['email'])}" style="color: #81C784; text-decoration: none;">{escape(site_info['email'])}</a>
                    </p>
                </div>

                <!-- What's Next -->
                <div style="background: #FFF9FC; padding: 20px; border-radius: 10px; margin-top: 25px; border-left: 4px solid #FF69B4;">
                    <h3 style="color: #FF69B4; margin: 0 0 10px 0; font-size: 16px;">📦 What happens next?</h3>
                    <ol style="color: #666; font-size: 14px; line-height: 1.8; margin: 0; padding-left: 20px;">
                        <li>We'll contact you on WhatsApp to confirm your order</li>
                        <li>Your order will be carefully prepared and packed</li>
                        <li>We'll ship it to your address</li>
                        <li>Pay cash when you receive your order</li>
                    </ol>
                </div>

                <!-- Footer -->
                <hr style="border: none; border-top: 2px solid #FFE5F0; margin: 40px 0 20px 0;">
                <p style="font-size: 12px; color: #999; text-align: center; margin: 10px 0;">
                    This is an automated email. Please do not reply to this message.
                </p>
                <p style="font-size: 12px; color: #999; text-align: center; margin: 10px 0;">
                    © 2024 Uplift. All rights reserved.
                </p>
                <p style="font-size: 11px; color: #CCC; text-align: center; margin: 10px 0;">
                    Designed & Developed By Details Looped
                </p>
            </div>
        </body>
    </html>
    """
    
    try:
        send_email_async(to_email, subject, body)
        log_action(f"✓ Order confirmation email sent to {to_email}")
        return True
    except Exception as e:
        log_action(f"✗ Failed to send confirmation email: {str(e)}")
        return False


# =================================================================
# OTHER ORDER ROUTES (UNCHANGED)
# =================================================================

@app.route('/order-confirmation/<order_number>')
@login_required
def order_confirmation(order_number):
    order = Order.query.filter_by(
        order_number=order_number,
        user_id=current_user.id
    ).first_or_404()
    
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    return render_template('order_confirmation.html',
                         order=order,
                         cart_count=cart_count)

@app.route('/orders')
@login_required
def user_orders():
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.created_at.desc()).all()
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    return render_template('orders.html',
                         orders=orders,
                         cart_count=cart_count)

# ============================================================================
# ADMIN ROUTES
# ============================================================================
# =================================================================
# NEW ROUTES FOR PRODUCT IMAGES
# =================================================================
# =================================================================
# NEW ROUTES FOR PRODUCT REVIEWS
# =================================================================
# ============================================================================
# ADMIN ORDERS MANAGEMENT - ADD THIS SECTION TO APP.PY
# ============================================================================

@app.route('/admin/orders')
@login_required
@admin_required
def admin_orders():
    """View all orders in admin panel"""
    db.session.expire_all()
    
    # Get all orders, newest first
    orders = Order.query.order_by(Order.created_at.desc()).all()
    
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    return render_template('admin_orders.html',
                         orders=orders,
                         cart_count=cart_count)


@app.route('/api/admin/orders/<int:order_id>/status', methods=['POST'])
@login_required
@admin_required
def update_order_status(order_id):
    """Update order status (returns stock on cancel) and optionally email the customer."""
    try:
        data = request.get_json() or {}
        new_status = data.get('status')
        
        if new_status not in ORDER_STATUS_LABELS:
            return jsonify({'success': False, 'message': 'Invalid status'}), 400
        
        order = Order.query.get_or_404(order_id)
        old_status = order.status
        if old_status == new_status:
            return jsonify({'success': True, 'message': f'Order is already {new_status}'})
        
        # Keep stock correct: cancelling returns items to stock, un-cancelling takes them again
        if new_status == 'cancelled' and old_status != 'cancelled':
            for item in order.order_items:
                if item.product:
                    item.product.stock_quantity += item.quantity
        elif old_status == 'cancelled' and new_status != 'cancelled':
            for item in order.order_items:
                if item.product:
                    item.product.stock_quantity = max(0, item.product.stock_quantity - item.quantity)
        
        order.status = new_status
        db.session.commit()
        log_action(f"Order #{order.order_number} status: {old_status} -> {new_status}")
        
        emailed = notify_customer_status(order)
        return jsonify({
            'success': True,
            'message': f'Order status updated to {new_status}' + (' and the customer was emailed' if emailed else '')
        })
    
    except Exception as e:
        db.session.rollback()
        app.logger.error(f"Error updating order status: {e}")
        return jsonify({'success': False, 'message': 'Could not update the order status. Please try again.'}), 500


def _order_items_html(items):
    rows = ''.join(
        f"<tr><td style='padding:8px;border-bottom:1px solid #eee;'>{escape(i['name'])}</td>"
        f"<td style='padding:8px;border-bottom:1px solid #eee;text-align:center;'>{i['quantity']}</td>"
        f"<td style='padding:8px;border-bottom:1px solid #eee;text-align:right;'>PKR {i['total']:,.0f}</td></tr>"
        for i in items)
    return f"<table style='width:100%;border-collapse:collapse;font-size:14px;'>{rows}</table>"


def notify_admin_new_order(order, items, subtotal, shipping_cost):
    """Email the shop owner about a new order (Admin > Settings > Order Notifications)."""
    try:
        config = get_notify_config()
        if not config['order_alert_enabled'] or not config['order_alert_email']:
            return
        site_info = get_site_info()
        admin_link = site_base_url() + url_for('admin_orders')
        body = f"""
        <div style="font-family:Arial,sans-serif;max-width:600px;margin:auto;">
            <h2 style="color:#2E7D32;">New order {escape(order.order_number)}</h2>
            <p><strong>{escape(order.shipping_first_name or '')} {escape(order.shipping_last_name or '')}</strong><br>
               Phone: {escape(order.shipping_phone or '')}<br>
               {('Email: ' + str(escape(order.email)) + '<br>') if order.email else ''}
               {escape(order.shipping_address or '')}, {escape(order.shipping_city or '')}</p>
            {_order_items_html(items)}
            <p style="text-align:right;">Subtotal: PKR {subtotal:,.0f}<br>
               Shipping: {'FREE' if not shipping_cost else f'PKR {shipping_cost:,.0f}'}<br>
               <strong>Total: PKR {order.total_amount:,.0f}</strong> (Cash on Delivery)</p>
            <p><a href="{admin_link}" style="background:#66BB6A;color:#fff;padding:10px 20px;border-radius:20px;text-decoration:none;">Open orders in admin</a></p>
            <p style="color:#999;font-size:12px;">Sent by your {escape(site_info['brand_name'])} website. Turn these emails off in Admin &gt; Settings.</p>
        </div>"""
        send_email_async(config['order_alert_email'],
                         f"New order {order.order_number} - PKR {order.total_amount:,.0f}", body)
    except Exception as e:
        app.logger.error(f"New order alert failed: {e}")


def notify_customer_status(order):
    """Email the customer when their order status changes. Returns True if an email was queued."""
    try:
        if not order.email or not get_notify_config()['status_emails_enabled']:
            return False
        site_info = get_site_info()
        label, message = ORDER_STATUS_LABELS.get(order.status, (order.status.title(), ''))
        track_link = site_base_url() + url_for('track_order')
        body = f"""
        <div style="font-family:Arial,sans-serif;max-width:600px;margin:auto;">
            <h2 style="color:#2E7D32;">Your order is now: {escape(label)}</h2>
            <p>Hi {escape(order.shipping_first_name or 'there')},</p>
            <p>{escape(message)}</p>
            <p>Order number: <strong>{escape(order.order_number)}</strong><br>
               Total: PKR {order.total_amount:,.0f} (Cash on Delivery)</p>
            <p><a href="{track_link}" style="background:#66BB6A;color:#fff;padding:10px 20px;border-radius:20px;text-decoration:none;">Track your order</a></p>
            <p style="color:#666;">Questions? WhatsApp us: <a href="{site_info['whatsapp_url']}">{escape(site_info['phone'])}</a></p>
            <p style="color:#999;font-size:12px;">{escape(site_info['brand_name'])}</p>
        </div>"""
        send_email_async(order.email, f"Order {order.order_number}: {label}", body)
        return True
    except Exception as e:
        app.logger.error(f"Status email failed: {e}")
        return False


# ============================================================================
# ADMIN ACCOUNT SETTINGS - ADD THIS SECTION
# ============================================================================

@app.route('/admin/account-settings', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_account_settings():
    """Admin account settings - change email and password"""
    if request.method == 'POST':
        data = request.get_json()
        action = data.get('action')
        
        # Verify current password first
        current_password = data.get('current_password')
        if not current_password or not check_password_hash(current_user.password, current_password):
            return jsonify({'success': False, 'message': 'Current password is incorrect'}), 401
        
        if action == 'change_email':
            new_email = data.get('new_email')
            
            # Validate email
            if not new_email or '@' not in new_email:
                return jsonify({'success': False, 'message': 'Invalid email address'}), 400
            
            # Check if email already exists
            existing_user = User.query.filter_by(email=new_email).first()
            if existing_user and existing_user.id != current_user.id:
                return jsonify({'success': False, 'message': 'Email already in use'}), 400
            
            # Update email
            current_user.email = new_email
            db.session.commit()
            
            log_action(f"✅ Admin email updated to: {new_email}")
            return jsonify({'success': True, 'message': 'Email updated successfully'})
        
        elif action == 'change_password':
            new_password = data.get('new_password')
            confirm_password = data.get('confirm_password')
            
            # Validate passwords
            if not new_password or len(new_password) < 6:
                return jsonify({'success': False, 'message': 'Password must be at least 6 characters'}), 400
            
            if new_password != confirm_password:
                return jsonify({'success': False, 'message': 'Passwords do not match'}), 400
            
            # Update password
            current_user.password = generate_password_hash(new_password)
            db.session.commit()
            
            log_action(f"✅ Admin password updated successfully")
            return jsonify({'success': True, 'message': 'Password updated successfully'})
        
        else:
            return jsonify({'success': False, 'message': 'Invalid action'}), 400
    
    # GET request
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    return render_template('admin_account_settings.html', cart_count=cart_count)

@app.route('/api/product-reviews/add', methods=['POST'])
def add_product_review():
    """Add a product review (authenticated or guest)"""
    try:
        data = request.get_json() or {}
        product_id = data.get('product_id')
        try:
            rating = int(data.get('rating'))
        except (TypeError, ValueError):
            return jsonify({'success': False, 'message': 'Please select a rating'}), 400
        comment = (data.get('comment') or '').strip()

        if not product_id or not rating or not comment:
            return jsonify({'success': False, 'message': 'Missing required fields'}), 400

        if rating < 1 or rating > 5:
            return jsonify({'success': False, 'message': 'Rating must be between 1 and 5'}), 400

        if len(comment) > 2000:
            return jsonify({'success': False, 'message': 'Review is too long (max 2000 characters)'}), 400

        product = db.session.get(Product, int(product_id)) if str(product_id).isdigit() else None
        if not product or not product.is_active:
            return jsonify({'success': False, 'message': 'Product not found'}), 404
        
        # Get author name
        if current_user.is_authenticated:
            author_name = f"{current_user.first_name} {current_user.last_name}"
            user_id = current_user.id
            # "Verified Purchase" only if this customer actually ordered this product
            is_verified = db.session.query(OrderItem.id).join(Order).filter(
                Order.user_id == current_user.id,
                OrderItem.product_id == product.id,
                Order.status != 'cancelled',
            ).first() is not None
        else:
            author_name = (data.get('author_name') or '').strip()[:100] or 'Anonymous'
            user_id = None
            is_verified = False
        
        review = ProductReview(
            product_id=product.id,
            user_id=user_id,
            author_name=author_name,
            rating=rating,
            comment=comment,
            is_verified=is_verified,
            is_approved=False  # shown on the site only after an admin approves it
        )
        
        db.session.add(review)
        db.session.commit()
        
        return jsonify({
            'success': True, 
            'message': 'Thank you! Your review will appear after it is approved.',
            'review_id': review.id
        })
    except Exception as e:
        db.session.rollback()
        log_action(f"Error adding review: {str(e)}")
        return jsonify({'success': False, 'message': 'Failed to submit review'}), 500

@app.route('/api/product-reviews/<int:product_id>')
def get_product_reviews(product_id):
    """Approved reviews for a product: summary, star breakdown, sorting and paging."""
    try:
        base = ProductReview.query.filter_by(product_id=product_id, is_approved=True)
        total = base.count()
        breakdown = {int(r): int(c) for r, c in db.session.query(ProductReview.rating, db.func.count(ProductReview.id))
                     .filter_by(product_id=product_id, is_approved=True).group_by(ProductReview.rating).all()}
        average = (sum(r * c for r, c in breakdown.items()) / total) if total else 0

        sort = request.args.get('sort', 'recent')
        order = {
            'highest': (ProductReview.rating.desc(), ProductReview.created_at.desc()),
            'lowest': (ProductReview.rating.asc(), ProductReview.created_at.desc()),
        }.get(sort, (ProductReview.created_at.desc(),))
        page = max(1, request.args.get('page', 1, type=int))
        per_page = min(50, max(1, request.args.get('per_page', 50, type=int)))
        reviews = base.order_by(*order).offset((page - 1) * per_page).limit(per_page).all()

        return jsonify({
            'success': True,
            'reviews': [{
                'id': r.id,
                'author_name': r.author_name,
                'rating': r.rating,
                'comment': r.comment,
                'is_verified': r.is_verified,
                'created_at': r.created_at.strftime('%B %d, %Y'),
            } for r in reviews],
            'average_rating': round(average, 1),
            'total_reviews': total,
            'breakdown': breakdown,
            'page': page,
            'has_more': page * per_page < total,
        })
    except Exception as e:
        app.logger.error(f"Error fetching reviews: {e}")
        return jsonify({'success': False, 'message': 'Failed to load reviews'}), 500

@app.route('/admin/product-reviews')
@login_required
@admin_required
def admin_product_reviews():
    """Manage all product reviews"""
    reviews = ProductReview.query.order_by(ProductReview.created_at.desc()).all()
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    return render_template('admin_product_reviews.html',
                         reviews=reviews,
                         cart_count=cart_count)

@app.route('/api/product-reviews/delete/<int:review_id>', methods=['POST'])
@login_required
@admin_required
def delete_product_review(review_id):
    """Delete a product review"""
    try:
        review = ProductReview.query.get_or_404(review_id)
        db.session.delete(review)
        db.session.commit()
        
        return jsonify({'success': True, 'message': 'Review deleted successfully'})
    except Exception as e:
        db.session.rollback()
        app.logger.exception('Request failed')
        return jsonify({'success': False, 'message': 'Something went wrong. Please try again.'}), 500

@app.route('/api/product-reviews/approve/<int:review_id>', methods=['POST'])
@login_required
@admin_required
def approve_product_review(review_id):
    """Approve/Unapprove a product review"""
    try:
        review = ProductReview.query.get_or_404(review_id)
        review.is_approved = not review.is_approved
        db.session.commit()
        
        status = 'approved' if review.is_approved else 'unapproved'
        return jsonify({'success': True, 'message': f'Review {status} successfully'})
    except Exception as e:
        db.session.rollback()
        app.logger.exception('Request failed')
        return jsonify({'success': False, 'message': 'Something went wrong. Please try again.'}), 500


@app.route('/admin/products/<int:product_id>/images')
@login_required
@admin_required
def admin_product_images(product_id):
    """Manage product images"""
    product = Product.query.get_or_404(product_id)
    images = ProductImage.query.filter_by(product_id=product_id).order_by(ProductImage.order).all()
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    return render_template('product_images.html',
                         product=product,
                         images=images,
                         cart_count=cart_count)


@app.route('/api/product-images/add', methods=['POST'])
@login_required
@admin_required
def add_product_image():
    """Add a new product image"""
    try:
        data = request.get_json()
        product_id = data.get('product_id')
        image_url = data.get('image_url')
        order = data.get('order', 0)
        is_primary = data.get('is_primary', False)
        
        # If setting as primary, remove primary from other images
        if is_primary:
            ProductImage.query.filter_by(product_id=product_id, is_primary=True).update({'is_primary': False})
        
        image = ProductImage(
            product_id=product_id,
            image_url=image_url,
            order=order,
            is_primary=is_primary
        )
        db.session.add(image)
        db.session.commit()
        
        return jsonify({'success': True, 'message': 'Image added successfully', 'image_id': image.id})
    except Exception as e:
        db.session.rollback()
        app.logger.exception('Request failed')
        return jsonify({'success': False, 'message': 'Something went wrong. Please try again.'}), 500
    


@app.route('/api/product-images/count/<int:product_id>')
@login_required
@admin_required
def get_product_images_count(product_id):
    """Get count of images for a product"""
    try:
        count = ProductImage.query.filter_by(product_id=product_id).count()
        return jsonify({
            'success': True,
            'count': count
        })
    except Exception as e:
        log_action(f"Error getting image count: {str(e)}")
        return jsonify({
            'success': False,
            'count': 0
        })

@app.route('/api/product-images/delete/<int:image_id>', methods=['POST'])
@login_required
@admin_required
def delete_product_image(image_id):
    """Delete a product image"""
    try:
        image = ProductImage.query.get_or_404(image_id)
        db.session.delete(image)
        db.session.commit()
        
        return jsonify({'success': True, 'message': 'Image deleted successfully'})
    except Exception as e:
        db.session.rollback()
        app.logger.exception('Request failed')
        return jsonify({'success': False, 'message': 'Something went wrong. Please try again.'}), 500

@app.route('/api/product-images/set-primary/<int:image_id>', methods=['POST'])
@login_required
@admin_required
def set_primary_image(image_id):
    """Set an image as primary"""
    try:
        image = ProductImage.query.get_or_404(image_id)
        
        # Remove primary from other images of this product
        ProductImage.query.filter_by(product_id=image.product_id, is_primary=True).update({'is_primary': False})
        
        # Set this as primary
        image.is_primary = True
        db.session.commit()
        
        return jsonify({'success': True, 'message': 'Primary image updated'})
    except Exception as e:
        db.session.rollback()
        app.logger.exception('Request failed')
        return jsonify({'success': False, 'message': 'Something went wrong. Please try again.'}), 500






@app.route('/api/upload-image', methods=['POST'])
@login_required
@admin_required
def upload_image():
    """Upload an image. Stored in Supabase Storage when configured (survives redeploys),
    otherwise in static/uploads on this machine."""
    if 'image' not in request.files or not request.files['image'].filename:
        return jsonify({'success': False, 'message': 'No file selected'}), 400
    file = request.files['image']
    if not allowed_file(file.filename):
        return jsonify({'success': False, 'message': 'Invalid file type. Allowed: PNG, JPG, JPEG, GIF, WEBP'}), 400
    data = file.read()
    content_type = sniff_image_type(data)
    if not content_type:
        return jsonify({'success': False, 'message': 'That file is not a valid image.'}), 400
    filename = datetime.now().strftime('%Y%m%d_%H%M%S_') + secrets.token_hex(3) + '_' + secure_filename(file.filename)
    try:
        image_url = store_upload(filename, data, content_type)
    except Exception as e:
        app.logger.error(f"Upload failed: {e}")
        return jsonify({'success': False, 'message': 'Upload failed. Please try again.'}), 500
    log_action(f"Image uploaded: {image_url}")
    return jsonify({'success': True, 'image_url': image_url, 'message': 'Image uploaded successfully'})


def sniff_image_type(data):
    """Content type from the file's first bytes (don't trust the file name)."""
    if data[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return 'image/png'
    if data[:6] in (b'GIF87a', b'GIF89a'):
        return 'image/gif'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp'
    return None


def store_upload(filename, data, content_type):
    """Save bytes and return a public URL."""
    supabase_url = os.environ.get('SUPABASE_URL', '').rstrip('/')
    service_key = os.environ.get('SUPABASE_SERVICE_KEY', '')
    if supabase_url and service_key:
        import urllib.request
        bucket = os.environ.get('SUPABASE_BUCKET', 'uploads')
        req = urllib.request.Request(f'{supabase_url}/storage/v1/object/{bucket}/{filename}', data=data, method='POST',
                                     headers={'Authorization': f'Bearer {service_key}', 'apikey': service_key,
                                              'Content-Type': content_type, 'x-upsert': 'false',
                                              'Cache-Control': 'max-age=31536000'})
        with urllib.request.urlopen(req, timeout=30) as resp:
            if resp.status >= 300:
                raise RuntimeError(f'Supabase upload returned {resp.status}')
        return f'{supabase_url}/storage/v1/object/public/{bucket}/{filename}'
    path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    with open(path, 'wb') as fh:
        fh.write(data)
    return '/static/uploads/' + filename


@app.route('/admin')
@login_required
@admin_required
def admin_dashboard():
    db.session.expire_all()
    
    products_count = Product.query.count()
    orders_count = Order.query.count()
    users_count = User.query.count()
    # Cancelled orders are not real revenue
    revenue = db.session.query(db.func.sum(Order.total_amount)).filter(Order.status != 'cancelled').scalar() or 0
    recent_orders = Order.query.order_by(Order.created_at.desc()).limit(5).all()
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    # Setup reminders shown at the top of the dashboard
    site_info = get_site_info()
    reminders = []
    if check_password_hash(current_user.password, DEV_ADMIN_PASSWORD):
        reminders.append(('You are still using the default admin password. Change it now.', url_for('admin_account_settings')))
    if site_info['phone'] == SITE_PLACEHOLDERS['phone'] or site_info['whatsapp_number'] == SITE_PLACEHOLDERS['whatsapp']:
        reminders.append(('Your phone / WhatsApp number is still a placeholder (+92 300 0000000). Customers and orders use it.', url_for('admin_settings')))
    pending_reviews = ProductReview.query.filter_by(is_approved=False).count()
    if pending_reviews:
        reminders.append((f'{pending_reviews} product review(s) waiting for your approval.', url_for('admin_product_reviews')))

    return render_template('dashboard.html',
                         reminders=reminders,
                         products_count=products_count,
                         orders_count=orders_count,
                         users_count=users_count,
                         revenue=revenue,
                         recent_orders=recent_orders,
                         cart_count=cart_count)

@app.route('/admin/products')
@login_required
@admin_required
def admin_products():
    db.session.expire_all()
    products = Product.query.order_by(Product.created_at.desc()).all()
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    return render_template('products.html',
                         products=products,
                         cart_count=cart_count)

@app.route('/admin/products/add', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_add_product():
    if request.method == 'POST':
        data = request.get_json() or {}
        product = Product()
        error = apply_product_form(product, data)
        if error:
            return jsonify({'success': False, 'message': error}), 400
        db.session.add(product)
        db.session.commit()
        log_action(f"Product added: {product.name} (ID: {product.id})")
        return jsonify({
            'success': True,
            'message': 'Product added successfully',
            'product_id': product.id
        })
    
    categories = Category.query.all()
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    return render_template('add_product.html',
                         categories=categories,
                         cart_count=cart_count)

@app.route('/admin/products/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_edit_product(id):
    product = Product.query.get_or_404(id)
    
    if request.method == 'POST':
        data = request.get_json() or {}
        was_sold_out = not product.in_stock
        error = apply_product_form(product, data)
        if error:
            db.session.rollback()
            return jsonify({'success': False, 'message': error}), 400
        db.session.commit()
        log_action(f"Product updated: {product.name}")
        message = 'Product updated successfully'
        if was_sold_out and product.in_stock and product.is_active:
            emailed = notify_back_in_stock(product)
            if emailed:
                message += f' and {emailed} waiting customer(s) were emailed that it is back in stock'
        return jsonify({'success': True, 'message': message})
    
    categories = Category.query.all()
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    return render_template('edit_product.html',
                         product=product,
                         categories=categories,
                         cart_count=cart_count)

@app.route('/admin/products/delete/<int:id>', methods=['POST'])
@login_required
@admin_required
def admin_delete_product(id):
    product = Product.query.get_or_404(id)
    has_orders = OrderItem.query.filter_by(product_id=product.id).first() is not None
    if has_orders:
        # Keep order history intact: hide the product instead of deleting it
        product.is_active = False
        db.session.commit()
        return jsonify({
            'success': True,
            'hidden': True,
            'message': f'"{product.name}" has past orders, so it was hidden from the website instead of deleted. '
                       'You can show it again anytime by editing it and ticking "Active".'
        })
    # No orders: remove everything that points at it, then the product itself
    Cart.query.filter_by(product_id=product.id).delete()
    Wishlist.query.filter_by(product_id=product.id).delete()
    ProductImage.query.filter_by(product_id=product.id).delete()
    ProductReview.query.filter_by(product_id=product.id).delete()
    StockAlert.query.filter_by(product_id=product.id).delete()
    name = product.name
    db.session.delete(product)
    db.session.commit()
    log_action(f"Product deleted: {name}")
    return jsonify({'success': True, 'message': f'"{name}" deleted'})


def clean_link(value):
    """Accept site paths (/collection/x) or full http(s) links; anything else becomes no link."""
    value = (value or '').strip()[:500]
    if value.startswith('/') and not value.startswith('//'):
        return value
    if value.startswith(('http://', 'https://')):
        return value
    return None


def slugify(text):
    text = re.sub(r'[^a-z0-9]+', '-', (text or '').lower()).strip('-')
    return text[:180]


def apply_product_form(product, data):
    """Validate admin product form data and copy it onto product. Returns an error message or None."""
    name = (data.get('name') or '').strip()
    if not name:
        return 'Product name is required.'
    slug = slugify(data.get('slug') or name)
    if not slug:
        return 'Please enter a URL slug using letters or numbers.'
    clash = Product.query.filter(Product.slug == slug, Product.id != product.id).first()
    if clash:
        return f'The URL "{slug}" is already used by "{clash.name}". Please choose a different slug.'
    try:
        price = float(data.get('price'))
        if price < 0:
            raise ValueError
    except (TypeError, ValueError):
        return 'Please enter a valid price.'
    compare_price = None
    if data.get('compare_price') not in (None, ''):
        try:
            compare_price = float(data.get('compare_price'))
        except (TypeError, ValueError):
            return 'Please enter a valid compare-at price, or leave it empty.'
        if compare_price <= price:
            compare_price = None  # a "was" price must be higher than the price to make sense
    try:
        stock = int(float(data.get('stock_quantity') or 0))
        if stock < 0:
            raise ValueError
    except (TypeError, ValueError):
        return 'Stock quantity must be 0 or more.'
    category_id = None
    if data.get('category_id'):
        try:
            category_id = int(data.get('category_id'))
        except (TypeError, ValueError):
            return 'Invalid category.'
        if not db.session.get(Category, category_id):
            return 'Selected category does not exist.'
    product.name = name[:200]
    product.slug = slug
    product.description = data.get('description')
    product.price = price
    product.compare_price = compare_price
    product.image_url = (data.get('image_url') or '').strip() or None
    product.stock_quantity = stock
    product.category_id = category_id
    product.is_featured = bool(data.get('is_featured', False))
    product.is_bestseller = bool(data.get('is_bestseller', False))
    product.is_active = bool(data.get('is_active', True))
    product.badge = (data.get('badge') or '').strip()[:40] or None
    for field in ('ingredients', 'benefits', 'how_to_use'):
        if field in data:
            setattr(product, field, (data.get(field) or '').strip() or None)
    return None

@app.route('/admin/hero-slides')
@login_required
@admin_required
def admin_hero_slides():
    db.session.expire_all()
    slides = HeroSlide.query.order_by(HeroSlide.order).all()
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    return render_template('hero_slides.html',
                         slides=slides,
                         cart_count=cart_count)

@app.route('/admin/hero-slides/add', methods=['POST'])
@login_required
@admin_required
def admin_add_hero_slide():
    data = request.get_json()
    
    slide = HeroSlide(
        image_url=data.get('image_url'),
        title=data.get('title'),
        subtitle=data.get('subtitle'),
        order=data.get('order', 0),
        is_active=data.get('is_active', True)
    )
    
    db.session.add(slide)
    db.session.commit()
    log_action(f"✓ Hero slide added: {slide.title}")
    
    return jsonify({'success': True, 'message': 'Hero slide added successfully'})

@app.route('/admin/hero-slides/edit/<int:id>', methods=['POST'])
@login_required
@admin_required
def admin_edit_hero_slide(id):
    slide = HeroSlide.query.get_or_404(id)
    data = request.get_json()
    
    slide.image_url = data.get('image_url')
    slide.title = data.get('title')
    slide.subtitle = data.get('subtitle')
    slide.order = data.get('order', 0)
    slide.is_active = data.get('is_active', True)
    
    db.session.commit()
    log_action(f"✓ Hero slide updated: {slide.title}")
    
    return jsonify({'success': True, 'message': 'Hero slide updated successfully'})

@app.route('/admin/hero-slides/delete/<int:id>', methods=['POST'])
@login_required
@admin_required
def admin_delete_hero_slide(id):
    slide = HeroSlide.query.get_or_404(id)
    db.session.delete(slide)
    db.session.commit()
    log_action(f"✓ Hero slide deleted: {slide.title}")
    
    return jsonify({'success': True, 'message': 'Hero slide deleted successfully'})

@app.route('/admin/routine-images')
@login_required
@admin_required
def admin_routine_images():
    db.session.expire_all()
    images = RoutineImage.query.order_by(RoutineImage.order).all()
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    return render_template('routine_images.html',
                         images=images,
                         cart_count=cart_count)

@app.route('/admin/routine-images/add', methods=['POST'])
@login_required
@admin_required
def admin_add_routine_image():
    data = request.get_json()
    
    image = RoutineImage(
        image_url=data.get('image_url'),
        title=data.get('title'),
        description=data.get('description'),
        order=data.get('order', 0),
        link_url=clean_link(data.get('link_url'))
    )
    
    db.session.add(image)
    db.session.commit()
    log_action(f"✓ Routine image added: {image.title}")
    
    return jsonify({'success': True, 'message': 'Routine image added successfully'})

@app.route('/admin/routine-images/edit/<int:id>', methods=['POST'])
@login_required
@admin_required
def admin_edit_routine_image(id):
    image = RoutineImage.query.get_or_404(id)
    data = request.get_json()
    
    image.image_url = data.get('image_url')
    image.title = data.get('title')
    image.description = data.get('description')
    image.order = data.get('order', 0)
    image.link_url = clean_link(data.get('link_url'))
    
    db.session.commit()
    log_action(f"✓ Routine image updated: {image.title}")
    
    return jsonify({'success': True, 'message': 'Routine image updated successfully'})

@app.route('/admin/routine-images/delete/<int:id>', methods=['POST'])
@login_required
@admin_required
def admin_delete_routine_image(id):
    image = RoutineImage.query.get_or_404(id)
    db.session.delete(image)
    db.session.commit()
    log_action(f"✓ Routine image deleted: {image.title}")
    
    return jsonify({'success': True, 'message': 'Routine image deleted successfully'})

@app.route('/admin/reviews')
@login_required
@admin_required
def admin_reviews():
    db.session.expire_all()
    reviews = Review.query.order_by(Review.created_at.desc()).all()
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    return render_template('reviews.html',
                         reviews=reviews,
                         cart_count=cart_count)

@app.route('/admin/reviews/add', methods=['POST'])
@login_required
@admin_required
def admin_add_review():
    data = request.get_json()
    
    review = Review(
        author_name=data.get('author_name'),
        rating=int(data.get('rating', 5)),
        text=data.get('text'),
        image_url=data.get('image_url'),
        is_featured=data.get('is_featured', False)
    )
    
    db.session.add(review)
    db.session.commit()
    log_action(f"✓ Review added: {review.author_name}")
    
    return jsonify({'success': True, 'message': 'Review added successfully'})

@app.route('/admin/reviews/edit/<int:id>', methods=['POST'])
@login_required
@admin_required
def admin_edit_review(id):
    review = Review.query.get_or_404(id)
    data = request.get_json()
    
    review.author_name = data.get('author_name')
    review.rating = int(data.get('rating', 5))
    review.text = data.get('text')
    review.image_url = data.get('image_url')
    review.is_featured = data.get('is_featured', False)
    
    db.session.commit()
    log_action(f"✓ Review updated: {review.author_name}")
    
    return jsonify({'success': True, 'message': 'Review updated successfully'})

@app.route('/admin/reviews/delete/<int:id>', methods=['POST'])
@login_required
@admin_required
def admin_delete_review(id):
    review = Review.query.get_or_404(id)
    db.session.delete(review)
    db.session.commit()
    log_action(f"✓ Review deleted: {review.author_name}")
    
    return jsonify({'success': True, 'message': 'Review deleted successfully'})

@app.route('/admin/content', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_content():
    if request.method == 'POST':
        data = request.get_json()
        
        for key, value in data.items():
            parts = key.split('_', 1)
            if len(parts) == 2:
                section, content_key = parts
                
                content = EditableContent.query.filter_by(
                    section=section,
                    key=content_key
                ).first()
                
                if content:
                    content.value = value
                    content.updated_at = datetime.utcnow()
                else:
                    content = EditableContent(
                        section=section,
                        key=content_key,
                        value=value,
                        content_type='text'
                    )
                    db.session.add(content)
        
        db.session.commit()
        log_action("✓ Website content updated")
        
        return jsonify({'success': True, 'message': 'Content updated successfully'})
    
    all_content = EditableContent.query.order_by(EditableContent.section, EditableContent.key).all()
    
    # Brand/contact/social details now live in Admin > Settings (one place for the whole site)
    moved_to_settings = {k for keys in LEGACY_CONTENT_KEYS.values() for k in keys} | {'banner_shipping_text'}
    content_by_section = {}
    for item in all_content:
        if f'{item.section}_{item.key}' in moved_to_settings:
            continue
        if item.section not in content_by_section:
            content_by_section[item.section] = []
        content_by_section[item.section].append(item)
    
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    return render_template('content_manager.html',
                         content_by_section=content_by_section,
                         cart_count=cart_count)

@app.route('/admin/settings', methods=['GET', 'POST'])
@login_required
@admin_required
def admin_settings():
    if request.method == 'POST':
        data = request.get_json() or {}
        allowed = {
            'brand_name', 'logo_url', 'phone', 'whatsapp', 'whatsapp_text', 'email', 'address',
            'facebook_url', 'instagram_url', 'tiktok_url', 'twitter_url',
            'free_shipping_enabled', 'free_shipping_threshold', 'return_days',
            'order_alert_enabled', 'order_alert_email', 'status_emails_enabled', 'meta_description', 'discount_style',
        }
        data = {k: ('' if v is None else str(v)).strip() for k, v in data.items() if k in allowed}

        if 'free_shipping_threshold' in data:
            try:
                threshold = float(data['free_shipping_threshold'])
                if threshold <= 0:
                    raise ValueError
            except (TypeError, ValueError):
                return jsonify({'success': False, 'message': 'Free shipping amount must be a number greater than 0'}), 400
            data['free_shipping_threshold'] = str(int(threshold)) if threshold.is_integer() else str(threshold)
        if 'discount_style' in data and data['discount_style'] not in DISCOUNT_STYLES:
            data['discount_style'] = 'percent_off'
        for toggle in ('free_shipping_enabled', 'order_alert_enabled', 'status_emails_enabled'):
            if toggle in data:
                data[toggle] = 'on' if data[toggle] == 'on' else 'off'
        if 'return_days' in data:
            try:
                days = int(float(data['return_days']))
                if days < 0 or days > 365:
                    raise ValueError
            except (TypeError, ValueError):
                return jsonify({'success': False, 'message': 'Return window must be a number of days between 0 and 365'}), 400
            data['return_days'] = str(days)
        if data.get('whatsapp'):
            digits = whatsapp_digits(data['whatsapp'])
            if not (10 <= len(digits) <= 15):
                return jsonify({'success': False, 'message': 'Please enter a valid WhatsApp number, e.g. 923001234567'}), 400
            data['whatsapp'] = digits
        for email_key in ('email', 'order_alert_email'):
            if data.get(email_key) and not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', data[email_key]):
                return jsonify({'success': False, 'message': f'Please enter a valid email address ({email_key.replace("_", " ")})'}), 400
        for url_key in ('facebook_url', 'instagram_url', 'tiktok_url', 'twitter_url'):
            if data.get(url_key) and not data[url_key].startswith(('http://', 'https://')):
                data[url_key] = 'https://' + data[url_key]

        for key, value in data.items():
            setting = SiteSetting.query.filter_by(key=key).first()
            if setting:
                setting.value = value
            else:
                db.session.add(SiteSetting(key=key, value=value))
        db.session.commit()
        log_action("Settings updated")
        return jsonify({'success': True, 'message': 'Settings saved successfully'})

    settings = {s.key: s.value for s in SiteSetting.query.all()}
    return render_template('settings.html',
                         settings=settings,
                         notify=get_notify_config(settings))


def get_notify_config(settings=None):
    """Order email notification settings (Admin > Settings)."""
    if settings is None:
        settings = {s.key: s.value for s in SiteSetting.query.all()}
    alert_email = (settings.get('order_alert_email') or '').strip()
    if not _usable(alert_email):
        alert_email = get_site_info(settings)['email']
    return {
        'order_alert_enabled': (settings.get('order_alert_enabled') or 'on') == 'on',
        'order_alert_email': alert_email,
        'status_emails_enabled': (settings.get('status_emails_enabled') or 'on') == 'on',
    }



# ============================================================================
# BUNDLE IMAGES ADMIN ROUTES
# ============================================================================

@app.route('/admin/bundle-images')
@login_required
@admin_required
def admin_bundle_images():
    db.session.expire_all()
    images = BundleImage.query.order_by(BundleImage.order).all()
    cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    
    return render_template('bundle_images.html',
                         images=images,
                         cart_count=cart_count)


@app.route('/admin/bundle-images/add', methods=['POST'])
@login_required
@admin_required
def admin_add_bundle_image():
    data = request.get_json()
    
    image = BundleImage(
        image_url=data.get('image_url'),
        title=data.get('title'),
        description=data.get('description'),
        price=float(data.get('price')) if data.get('price') else None,
        compare_price=float(data.get('compare_price')) if data.get('compare_price') else None,  # ADD THIS LINE
        order=data.get('order', 0),
        is_active=data.get('is_active', True)
    )
    
    db.session.add(image)
    db.session.commit()
    log_action(f"✅ Bundle image added: {image.title}")
    
    return jsonify({'success': True, 'message': 'Bundle image added successfully'})


@app.route('/admin/bundle-images/edit/<int:id>', methods=['POST'])
@login_required
@admin_required
def admin_edit_bundle_image(id):
    image = BundleImage.query.get_or_404(id)
    data = request.get_json()
    
    image.image_url = data.get('image_url')
    image.title = data.get('title')
    image.description = data.get('description')
    image.price = float(data.get('price')) if data.get('price') else None
    image.compare_price = float(data.get('compare_price')) if data.get('compare_price') else None  # ADD THIS LINE
    image.order = data.get('order', 0)
    image.is_active = data.get('is_active', True)
    
    db.session.commit()
    log_action(f"✅ Bundle image updated: {image.title}")
    
    return jsonify({'success': True, 'message': 'Bundle image updated successfully'})

@app.route('/admin/bundle-images/delete/<int:id>', methods=['POST'])
@login_required
@admin_required
def admin_delete_bundle_image(id):
    image = BundleImage.query.get_or_404(id)
    db.session.delete(image)
    db.session.commit()
    log_action(f"✓ Bundle image deleted: {image.title}")
    
    return jsonify({'success': True, 'message': 'Bundle image deleted successfully'})
# ============================================================================
# ERROR HANDLERS
# ============================================================================

@app.errorhandler(404)
def not_found(error):
    cart_count = get_cart_count()
    if current_user.is_authenticated:
        cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    return render_template('404.html', cart_count=cart_count), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    cart_count = get_cart_count()
    if current_user.is_authenticated:
        cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    return render_template('500.html', cart_count=cart_count), 500

@app.errorhandler(403)
def forbidden(error):
    cart_count = get_cart_count()
    if current_user.is_authenticated:
        cart_count = Cart.query.filter_by(user_id=current_user.id).count()
    return render_template('403.html', cart_count=cart_count), 403

# ============================================================================
# DATABASE INITIALIZATION
# ============================================================================

DEV_ADMIN_EMAIL = 'admin@uplift.com'
DEV_ADMIN_PASSWORD = 'admin123'


def init_database():
    with app.app_context():
        ensure_schema()  # create missing tables + add new columns to old databases
        log_action("✓ Database tables created")
        
        # First admin account. In production the credentials must come from the
        # ADMIN_EMAIL / ADMIN_PASSWORD environment variables (no default password).
        if not User.query.filter_by(is_admin=True).first():
            admin_email = os.environ.get('ADMIN_EMAIL') or (None if IS_PRODUCTION else DEV_ADMIN_EMAIL)
            admin_password = os.environ.get('ADMIN_PASSWORD') or (None if IS_PRODUCTION else DEV_ADMIN_PASSWORD)
            if admin_email and admin_password:
                db.session.add(User(
                    email=admin_email,
                    password=generate_password_hash(admin_password),
                    first_name='Admin',
                    last_name='User',
                    is_admin=True,
                    is_verified=True
                ))
                db.session.commit()
                log_action("Admin user created")
            else:
                app.logger.error('No admin account exists. Set ADMIN_EMAIL and ADMIN_PASSWORD and restart.')
        
        if Category.query.count() == 0:
            # Shop by Category - Main product categories (INCLUDING BUNDLES)
            categories = [
                {'name': 'Facewash', 'slug': 'facewash', 'description': 'Cleansing face wash products'},
                {'name': 'Sunscreen', 'slug': 'sunscreen', 'description': 'Sun protection products'},
                {'name': 'Serum', 'slug': 'serum', 'description': 'Treatment serums'},
                {'name': 'Cream', 'slug': 'cream', 'description': 'Nourishing creams'},
                {'name': 'Moisturizer', 'slug': 'moisturizer', 'description': 'Hydrating moisturizers'},
                {'name': 'Bundles', 'slug': 'bundles', 'description': 'Product bundles and sets'},
            ]
            
            for cat_data in categories:
                category = Category(**cat_data)
                db.session.add(category)
            
            db.session.commit()
            
            # Shop by Skin Concern - Create parent category first
            skin_concern_parent = Category(
                name='Skin Concerns',
                slug='skin-concerns',
                description='Shop by your skin concern'
            )
            db.session.add(skin_concern_parent)
            db.session.commit()
            
            # Now create child categories with parent_id
            skin_concerns = [
                {'name': 'Oily Skin and Pores', 'slug': 'oily-skin-pores', 'description': 'Products for oily skin and pore care', 'parent_id': skin_concern_parent.id},
                {'name': 'Dry Skin and Barrier Repair', 'slug': 'dry-skin-barrier-repair', 'description': 'Products for dry skin and barrier repair', 'parent_id': skin_concern_parent.id},
                {'name': 'Sun Protection', 'slug': 'sun-protection', 'description': 'Products for sun protection and UV defense', 'parent_id': skin_concern_parent.id},
                {'name': 'Healthy Aging', 'slug': 'healthy-aging', 'description': 'Anti-aging and skin rejuvenation products', 'parent_id': skin_concern_parent.id},
                {'name': 'Acne/Blemishes', 'slug': 'acne-blemishes', 'description': 'Products for acne treatment and blemish control', 'parent_id': skin_concern_parent.id},
            ]
            
            for concern_data in skin_concerns:
                concern = Category(**concern_data)
                db.session.add(concern)
            
            db.session.commit()
            log_action("✓ Default categories (including Bundles) and skin concerns created")
        
        # Demo products/slides are no longer created automatically.
        # Run `python seed_demo_data.py` to load the demo catalogue.
        
        # ============================================================================
        # ❌ REMOVED: Sample reviews are no longer auto-created on database init
        # Reviews are now managed ONLY through the admin panel at /admin/reviews
        # ============================================================================
        # The following code has been REMOVED:
        # - No more automatic creation of Omar Farooq and Noor Eman reviews
        # - Admins must manually add reviews through the admin interface
        # - This ensures all reviews are intentional and can be properly managed
        # ============================================================================
        
        if EditableContent.query.count() == 0:
            default_content = [
                {'section': 'banner', 'key': 'shipping_text', 'value': 'Free Shipping on Orders Over PKR 3000', 'content_type': 'text'},
                {'section': 'banner', 'key': 'whatsapp_url', 'value': 'https://wa.me/923000000000', 'content_type': 'url'},
                {'section': 'banner', 'key': 'facebook_url', 'value': '', 'content_type': 'url'},
                {'section': 'banner', 'key': 'instagram_url', 'value': '', 'content_type': 'url'},
                {'section': 'brand', 'key': 'name', 'value': 'UPLIFT', 'content_type': 'text'},
                {'section': 'brand', 'key': 'logo_url', 'value': '/static/images/logo.png', 'content_type': 'image'},
                {'section': 'content', 'key': 'uplift_gif_url', 'value': '', 'content_type': 'image'},
                {'section': 'sections', 'key': 'routine_title', 'value': 'Build Your Routine', 'content_type': 'text'},
                {'section': 'sections', 'key': 'selfcare_title', 'value': 'Self Care, Simplified', 'content_type': 'text'},
                {'section': 'sections', 'key': 'bestsellers_title', 'value': 'Our Best Sellers', 'content_type': 'text'},
                {'section': 'sections', 'key': 'bundles_title', 'value': 'BUNDLES', 'content_type': 'text'},
                {'section': 'sections', 'key': 'bundles_subtitle', 'value': 'Get More, Pay Less', 'content_type': 'text'},
                {'section': 'sections', 'key': 'journey_title', 'value': 'Uplift Journey', 'content_type': 'text'},
                {'section': 'content', 'key': 'feature_image_url', 'value': '/static/images/demo/bundle-trio.jpg', 'content_type': 'image'},
                {'section': 'icons', 'key': 'icon1_url', 'value': '', 'content_type': 'image'},
                {'section': 'icons', 'key': 'icon1_alt', 'value': 'Natural Ingredients', 'content_type': 'text'},
                {'section': 'icons', 'key': 'icon2_url', 'value': '', 'content_type': 'image'},
                {'section': 'icons', 'key': 'icon2_alt', 'value': 'Science Backed', 'content_type': 'text'},
                {'section': 'icons', 'key': 'icon3_url', 'value': '', 'content_type': 'image'},
                {'section': 'icons', 'key': 'icon3_alt', 'value': 'Cruelty Free', 'content_type': 'text'},
                {'section': 'icons', 'key': 'icon4_url', 'value': '', 'content_type': 'image'},
                {'section': 'icons', 'key': 'icon4_alt', 'value': 'Eco Friendly', 'content_type': 'text'},
                {'section': 'icons', 'key': 'icon5_url', 'value': '', 'content_type': 'image'},
                {'section': 'icons', 'key': 'icon5_alt', 'value': 'Premium Quality', 'content_type': 'text'},
                {'section': 'newsletter', 'key': 'title', 'value': 'Get Latest Stories', 'content_type': 'text'},
                {'section': 'newsletter', 'key': 'subtitle', 'value': 'Know about uplift promotions or brand content with your subscriptions', 'content_type': 'text'},
                {'section': 'footer', 'key': 'phone', 'value': '+92 300 0000000', 'content_type': 'text'},
                {'section': 'footer', 'key': 'email', 'value': 'upliftbeautypakistan@gmail.com', 'content_type': 'text'},
                {'section': 'footer', 'key': 'address', 'value': 'Lahore, Pakistan', 'content_type': 'text'},
                {'section': 'footer', 'key': 'whatsapp_url', 'value': 'https://wa.me/923000000000', 'content_type': 'url'},
                {'section': 'footer', 'key': 'whatsapp_text', 'value': "Hey, Let's chat about Uplift.", 'content_type': 'text'},
                {'section': 'footer', 'key': 'facebook_url', 'value': '', 'content_type': 'url'},
                {'section': 'footer', 'key': 'instagram_url', 'value': '', 'content_type': 'url'},
                {'section': 'footer', 'key': 'copyright', 'value': 'Designed & Developed By Details Looped', 'content_type': 'text'},
            ]
            
            for content_data in default_content:
                content = EditableContent(**content_data)
                db.session.add(content)
            
            db.session.commit()
            log_action("✓ Editable content created")
        
        log_action("✓ Database initialized successfully!")
        log_action("ℹ️  Reviews can be managed at: /admin/reviews")
# ============================================================================
# MAIN
# ============================================================================
@app.teardown_appcontext
def shutdown_session(exception=None):
    db.session.remove()


# Make sure the database has every table/column the code expects. This also
# runs under gunicorn (production), where the __main__ block below never runs.
with app.app_context():
    try:
        ensure_schema()
    except Exception as schema_error:
        app.logger.error(f'Database schema check failed: {schema_error}')

if __name__ == '__main__':
    init_database()
    print("🌸 UPLIFT E-COMMERCE WEBSITE 🌸")
    print("="*60)
    print("\n📱 Website URL: http://localhost:5000")
    print("🔐 Admin Panel: http://localhost:5000/admin")
    print("\n👤 Local admin login (development only):")
    print(f"   Email: {DEV_ADMIN_EMAIL}")
    print(f"   Password: {DEV_ADMIN_PASSWORD}  (change it in Admin > Account Settings)")
    
    app.run(host='0.0.0.0', port=5000)
    
 