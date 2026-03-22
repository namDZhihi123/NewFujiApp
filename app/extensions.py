"""Flask extensions initialization"""

from flask import request
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_jwt_extended import JWTManager
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_marshmallow import Marshmallow
from flask_wtf.csrf import CSRFProtect

# Initialize extensions
db = SQLAlchemy()
migrate = Migrate()
jwt = JWTManager()
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["1000 per hour"]
)
ma = Marshmallow()


# Custom CSRF configuration to completely disable for API routes
class CustomCSRFProtect(CSRFProtect):
    def protect(self):
        # Skip CSRF protection for API routes
        if request.path.startswith('/api/'):
            return
        # Call the original protect method for other routes
        return super().protect()


# Export a single CSRF instance used everywhere (decorators + app init)
csrf = CustomCSRFProtect()

def init_extensions(app):
    """Initialize all Flask extensions with the app"""
    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    limiter.init_app(app)
    ma.init_app(app)

    # Initialize CSRF (custom) and expose via app.csrf for compatibility
    csrf.init_app(app)
    app.csrf = csrf