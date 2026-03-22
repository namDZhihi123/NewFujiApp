"""Flask application factory"""

from flask import Flask
from app.extensions import init_extensions
from config import get_config
import os


def create_app(config_name=None):
    """Create and configure Flask application"""
    
    # Determine config
    if config_name is None:
        config_name = os.environ.get('FLASK_ENV', 'default')
    
    # Create Flask app
    app = Flask(__name__)
    
    # Load configuration
    config_class = get_config(config_name)
    app.config.from_object(config_class)
    
    # Initialize extensions
    init_extensions(app)
    
    # Initialize custom database
    from app.db import init_db
    init_db(app)

    # Lightweight runtime migrations (for older SQL dumps)
    with app.app_context():
        from app.utils.db_migrations import (
            ensure_orders_discount_columns,
            ensure_orders_momo_columns,
            ensure_products_schema,
            ensure_offer_subscriptions_schema,
            ensure_loyalty_schema,
            ensure_inventory_tables,
        )
        ensure_orders_momo_columns()
        ensure_orders_discount_columns()
        ensure_products_schema()
        ensure_offer_subscriptions_schema()
        ensure_loyalty_schema()
        ensure_inventory_tables()
    
    # Register Jinja filters
    @app.template_filter('vnd')
    def format_vnd(amount):
        """Format number as Vietnamese Dong currency"""
        try:
            if amount is None or amount == '':
                return "0 ₫"
            # Convert to float first, then to int
            num = int(float(amount))
            return f"{num:,}₫".replace(',', '.')
        except (ValueError, TypeError):
            return "0 ₫"
    
    @app.template_filter('avatar_icon')
    def get_avatar_icon(user):
        """Get avatar icon for user"""
        from app.utils.avatar_utils import get_default_avatar_icon
        return get_default_avatar_icon(user.id, user.username)
    
    @app.template_filter('avatar_color')
    def get_avatar_color(user):
        """Get avatar color for user"""
        from app.utils.avatar_utils import get_default_avatar_color
        return get_default_avatar_color(user.id, user.username)
    
    @app.template_filter('avatar_initials')
    def get_avatar_initials(user):
        """Get avatar initials for user"""
        from app.utils.avatar_utils import get_avatar_initials
        return get_avatar_initials(user.full_name, user.username)
    
    # Add context processor for current user
    @app.context_processor
    def inject_current_user():
        """Inject current user into all templates"""
        from app.auth import get_current_user
        return dict(current_user=get_current_user())
    
    # Import and register blueprints
    from app.api import api_bp
    app.register_blueprint(api_bp)
    
    # CSRF is now handled by the custom CSRFProtect class in extensions.py
    
    # Import and register frontend blueprints
    from app.blueprints.site.views import site_bp
    app.register_blueprint(site_bp)
    
    # Import and register admin blueprint
    from app.blueprints.admin import admin_bp
    app.register_blueprint(admin_bp)
    
    # Import and register chat bot blueprint
    from app.blueprints.chat_bot import chat_bot_bp
    app.register_blueprint(chat_bot_bp)
    
    # Register CLI commands
    @app.cli.command()
    def init_descriptions():
        """Initialize product descriptions"""
        from app.cli import init_product_descriptions
        init_product_descriptions()
    
    # Register error handlers
    from app.api.errors import register_error_handlers
    register_error_handlers(app)
    
    @app.route('/health')
    def health_check():
        return {'status': 'healthy'}, 200
    
    # Error handlers
    @app.errorhandler(404)
    def not_found_error(error):
        from flask import render_template
        return render_template('404.html'), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        from flask import render_template
        return render_template('500.html'), 500
    
    return app