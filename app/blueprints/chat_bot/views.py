"""Chat Bot Views"""

from flask import render_template, request, jsonify, current_app
from app.blueprints.chat_bot import chat_bot_bp
from app.extensions import limiter
import logging

# Configure logging
logger = logging.getLogger(__name__)

@chat_bot_bp.route('/')
def chat_interface():
    """Chat bot interface page"""
    return render_template('chat_bot/chat.html')

@chat_bot_bp.route('/api/message', methods=['POST'])
@limiter.limit("10 per minute")
def send_message():
    """
    Handle chat message from user
    Expected JSON: {"message": "user message", "conversation_id": "optional"}
    """
    try:
        data = request.get_json()
        if not data or 'message' not in data:
            return jsonify({'error': 'Message is required'}), 400
        
        user_message = data['message'].strip()
        if not user_message:
            return jsonify({'error': 'Message cannot be empty'}), 400
        
        # Log the incoming message for debugging
        logger.info(f"User message: {user_message}")
        
        # Call the chat API endpoint
        import requests
        chat_api_url = request.url_root + 'api/v1/chat/message'
        
        try:
            response = requests.post(
                chat_api_url,
                json={'message': user_message},
                timeout=30
            )
            
            if response.status_code == 200:
                return jsonify(response.json())
            else:
                logger.error(f"Chat API error: {response.status_code}")
                return jsonify({
                    'response': 'Xin lỗi, tôi gặp sự cố kỹ thuật. Vui lòng thử lại sau.',
                    'status': 'error'
                }), 500
                
        except requests.RequestException as e:
            logger.error(f"Chat API request failed: {e}")
            return jsonify({
                'response': 'Xin lỗi, tôi gặp sự cố kỹ thuật. Vui lòng thử lại sau.',
                'status': 'error'
            }), 500
            
    except Exception as e:
        logger.error(f"Chat endpoint error: {e}")
        return jsonify({
            'response': 'Xin lỗi, tôi gặp sự cố kỹ thuật. Vui lòng thử lại sau hoặc liên hệ với chúng tôi để được hỗ trợ.',
            'status': 'error'
        }), 500

@chat_bot_bp.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint for chat bot"""
    try:
        # Check if chat API is available
        import requests
        chat_api_url = request.url_root + 'api/v1/chat/health'
        
        try:
            response = requests.get(chat_api_url, timeout=5)
            if response.status_code == 200:
                return jsonify({
                    'status': 'healthy',
                    'service': 'chat_bot_frontend',
                    'chat_api': 'connected'
                })
            else:
                return jsonify({
                    'status': 'unhealthy',
                    'service': 'chat_bot_frontend',
                    'chat_api': 'disconnected'
                }), 500
        except requests.RequestException:
            return jsonify({
                'status': 'unhealthy',
                'service': 'chat_bot_frontend',
                'chat_api': 'disconnected'
            }), 500
            
    except Exception as e:
        return jsonify({
            'status': 'unhealthy',
            'service': 'chat_bot_frontend',
            'error': str(e)
        }), 500

# Error handlers
@chat_bot_bp.errorhandler(429)
def ratelimit_handler(e):
    return jsonify({
        'response': 'Bạn đã gửi quá nhiều tin nhắn. Vui lòng chờ một chút rồi thử lại.',
        'status': 'rate_limited'
    }), 429

@chat_bot_bp.errorhandler(400)
def bad_request_handler(e):
    return jsonify({
        'response': 'Tin nhắn không hợp lệ. Vui lòng thử lại.',
        'status': 'error'
    }), 400

@chat_bot_bp.errorhandler(500)
def internal_error_handler(e):
    return jsonify({
        'response': 'Xin lỗi, tôi gặp sự cố kỹ thuật. Vui lòng thử lại sau.',
        'status': 'error'
    }), 500
