"""API Blueprint initialization"""

from flask import Blueprint

# Create blueprints
api_bp = Blueprint('api', __name__, url_prefix='/api/v1')

# Import routes to register them
from app.api import public, auth, chat, backend

# Register chat and backend blueprints with api blueprint
api_bp.register_blueprint(chat.chat_bp)
api_bp.register_blueprint(backend.backend_bp)