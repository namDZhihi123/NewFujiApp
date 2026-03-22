"""Chat Bot Blueprint"""

from flask import Blueprint

# Create chat bot blueprint
chat_bot_bp = Blueprint('chat_bot', __name__, url_prefix='/chat')

# Import routes to register them
from app.blueprints.chat_bot import views
