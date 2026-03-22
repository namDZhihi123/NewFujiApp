"""
Chat History Model
Stores chat messages between users and AI chatbot
"""

from app.extensions import db
from app.models import BaseModel
from datetime import datetime


class ChatHistory(BaseModel):
    """Model for storing chat history"""
    
    __tablename__ = 'chat_history'
    
    # User identification
    user_id = db.Column(db.BigInteger, db.ForeignKey('users.id'), nullable=True)
    session_id = db.Column(db.String(255), nullable=False, index=True)
    
    # Message content
    message = db.Column(db.Text, nullable=False)
    is_user_message = db.Column(db.Boolean, nullable=False, default=True)
    
    # AI response metadata
    ai_response = db.Column(db.Text, nullable=True)
    backend_request = db.Column(db.Text, nullable=True)  # JSON string of backend request
    backend_response = db.Column(db.Text, nullable=True)  # JSON string of backend response
    
    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    user = db.relationship('User', backref='chat_history')
    
    def __repr__(self):
        return f'<ChatHistory {self.id}: {self.message[:50]}...>'
    
    def to_dict(self):
        """Convert to dictionary for JSON serialization"""
        return {
            'id': self.id,
            'user_id': self.user_id,
            'session_id': self.session_id,
            'message': self.message,
            'is_user_message': self.is_user_message,
            'ai_response': self.ai_response,
            'backend_request': self.backend_request,
            'backend_response': self.backend_response,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
