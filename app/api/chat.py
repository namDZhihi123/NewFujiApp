"""
Chat API for AI Chatbot
Handles communication with AWS Bedrock Claude 3 Haiku model
"""

import os
import json
import re
import boto3
from typing import Optional
from flask import Blueprint, request, jsonify, current_app, session
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from functools import wraps
from .no_csrf import no_csrf
from app.models.chat_history import ChatHistory
from app.extensions import db
from app.auth import get_current_user
import logging

# Initialize rate limiter
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["200 per day", "50 per hour"]
)

chat_bp = Blueprint('chat', __name__, url_prefix='/chat')

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class BedrockChatbot:
    """AWS Bedrock Claude 3 Haiku chatbot client with mock fallback"""
    
    def __init__(self):
        """Initialize Bedrock client with fallback to mock AI"""
        # Get AWS credentials from environment variables
        self.aws_access_key = os.environ.get('AWS_ACCESS_KEY_ID')
        self.aws_secret_key = os.environ.get('AWS_SECRET_ACCESS_KEY')
        self.aws_region = os.environ.get('AWS_REGION', 'us-east-1')
        self.model_id = os.environ.get('BEDROCK_MODEL', 'anthropic.claude-3-haiku-20240307-v1:0')
        self.max_tokens = int(os.environ.get('MAX_TOKENS', 1000))
        self.temperature = float(os.environ.get('TEMPERATURE', 0.7))
        
        logger.info(f"Initializing BedrockChatbot with model: {self.model_id}")
        logger.info(f"Max tokens: {self.max_tokens}, Temperature: {self.temperature}")
        
        # Initialize Bedrock client
        self.bedrock_client = None
        self.bedrock_available = False
        
        try:
            if self.aws_access_key and self.aws_secret_key:
                self.bedrock_client = boto3.client(
                    'bedrock-runtime',
                    aws_access_key_id=self.aws_access_key,
                    aws_secret_access_key=self.aws_secret_key,
                    region_name=self.aws_region
                )
                
                # Test Bedrock access with a simple call
                test_body = {
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 10,
                    "temperature": 0.1,
                    "messages": [{"role": "user", "content": "test"}]
                }
                
                test_response = self.bedrock_client.invoke_model(
                    modelId=self.model_id,
                    body=json.dumps(test_body)
                )
                
                self.bedrock_available = True
                logger.info("Bedrock client initialized and tested successfully")
            else:
                logger.warning("AWS credentials not found in environment variables")
                self.bedrock_available = False
                
        except Exception as e:
            logger.warning(f"Bedrock not available: {e}")
            self.bedrock_available = False
    
    def load_system_prompt(self):
        """Load system prompt from file"""
        try:
            prompt_path = os.path.join(os.path.dirname(__file__), '..', 'chatbot_prompt.txt')
            with open(prompt_path, 'r', encoding='utf-8') as f:
                return f.read().strip()
        except Exception as e:
            logger.error(f"Failed to load system prompt: {e}")
            return "Bạn là trợ lý AI cho website bán hoa quả Fuji Fruit."
    
    def extract_backend_request(self, text):
        """Extract BACKEND_REQUEST_JSON from AI response"""
        pattern = r'<<<BACKEND_REQUEST_JSON\s*(.*?)\s*BACKEND_REQUEST_JSON>>>'
        match = re.search(pattern, text, re.DOTALL)
        if match:
            try:
                json_str = match.group(1).strip()
                return json.loads(json_str)
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse backend request JSON: {e}")
                return None
        return None
    
    def call_bedrock(self, messages):
        """Call AWS Bedrock Claude 3 Haiku or use mock AI as fallback"""
        
        # Try Bedrock first if available
        if self.bedrock_available and self.bedrock_client:
            try:
                # Prepare the request body for Claude 3
                body = {
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": self.max_tokens,
                    "temperature": self.temperature,
                    "messages": messages
                }
                
                # Add system prompt if it's the first message
                if len(messages) == 1:
                    body["system"] = self.load_system_prompt()
                
                # Call Bedrock
                response = self.bedrock_client.invoke_model(
                    modelId=self.model_id,
                    body=json.dumps(body)
                )
                
                # Parse response
                response_body = json.loads(response['body'].read())
                ai_text = response_body['content'][0]['text']
                
                # Handle encoding issues for Windows
                try:
                    return ai_text
                except UnicodeEncodeError:
                    # Fallback for encoding issues
                    return ai_text.encode('utf-8', errors='ignore').decode('utf-8')
                
            except Exception as e:
                logger.error(f"Bedrock API call failed: {e}")
                self.bedrock_available = False
                return "Xin lỗi, tôi gặp sự cố kỹ thuật với hệ thống AI. Vui lòng thử lại sau hoặc liên hệ với chúng tôi để được hỗ trợ."
        
        # No fallback - return error message
        return "Xin lỗi, hệ thống AI hiện tại không khả dụng. Vui lòng kiểm tra cấu hình AWS Bedrock hoặc liên hệ quản trị viên."

# Initialize chatbot
chatbot = BedrockChatbot()


PRODUCT_LIST_INTENTS = {
    'SEARCH_PRODUCTS',
    'SEARCH_BY_CATEGORY',
    'SEARCH_BY_PRICE_RANGE',
    'SEARCH_DISCOUNTED_PRODUCTS',
    'GET_TOP_PRODUCTS',
    'SEARCH_BY_ORIGIN',
    'SEARCH_COMBO_GIFTS',
    'SEARCH_PREMIUM_FRUITS',
    'SEARCH_SEASONAL_FRUITS',
    'SEARCH_HIGH_RATED_PRODUCTS',
}


def _build_product_links(backend_request, backend_data, is_admin: bool):
    if not backend_request or not isinstance(backend_request, dict):
        return []

    intent = backend_request.get('intent')
    if intent not in PRODUCT_LIST_INTENTS:
        return []

    if not backend_data or backend_data.get('status') != 'success':
        return []

    items = backend_data.get('data')
    if not isinstance(items, list):
        return []

    # Limit product links to match AI response (prevent mismatch)
    # AI typically mentions 3-5 products, so we limit links to 5
    MAX_PRODUCT_LINKS = 5
    items_to_process = items[:MAX_PRODUCT_LINKS]
    
    # Log category info for debugging mismatch
    if items_to_process:
        categories = [item.get('categories', []) for item in items_to_process if isinstance(item, dict)]
        logger.info(f"Building links from {len(items_to_process)} products, categories: {categories}")

    params = backend_request.get('params') or {}
    query_text = str(params.get('query_text', '')).strip().lower()

    links = []
    for item in items_to_process:
        if not isinstance(item, dict):
            continue

        product_id = item.get('id')
        name = item.get('name')
        slug = item.get('slug')

        if not name:
            continue

        if query_text:
            item_name = str(name).lower()
            item_categories = item.get('categories') if isinstance(item.get('categories'), list) else []
            category_text = ' '.join(str(cat).lower() for cat in item_categories)
            if query_text not in item_name and query_text not in category_text:
                continue

        # Chatbot links should always lead to the public product information page.
        # Admin product management (create/edit) remains available only inside /admin.
        if slug:
            url = f"/p/{slug}"
        else:
            url = None

        if url:
            links.append({'title': str(name), 'url': url})

    return links

def get_or_create_chat_session():
    """Get or create a chat session ID."""
    chat_session_id = session.get('chat_session_id')
    if not chat_session_id:
        import uuid
        chat_session_id = str(uuid.uuid4())
        session['chat_session_id'] = chat_session_id
    return chat_session_id


def _get_client_chat_session_id_from_request(data: Optional[dict] = None) -> Optional[str]:
    """Read a client-provided chat session id from JSON body, querystring, or headers."""
    client_id = None
    if isinstance(data, dict):
        client_id = data.get('chat_session_id')
    if not client_id:
        client_id = request.args.get('chat_session_id')
    if not client_id:
        client_id = request.headers.get('X-Chat-Session-Id')
    if not client_id:
        return None

    client_id = str(client_id).strip()
    if not client_id:
        return None

    # Validate uuid format to avoid unbounded/garbage session ids.
    import uuid
    try:
        uuid.UUID(client_id)
    except Exception:
        return None

    return client_id


def get_or_create_chat_session_from_request(data: Optional[dict] = None) -> str:
    """Get/create chat session id, preferring the client id if provided.

    This allows chat history to persist across page navigation and even after
    logout/login (since browser localStorage survives session cookie clearing).
    """
    client_id = _get_client_chat_session_id_from_request(data)
    if client_id:
        session['chat_session_id'] = client_id
        return client_id
    return get_or_create_chat_session()

def save_chat_message(user_message, ai_response, backend_request=None, backend_response=None):
    """Save chat message to database"""
    try:
        # Get current user and session
        current_user = get_current_user()
        chat_session_id = get_or_create_chat_session()
        
        logger.info(f"Saving chat message - Session: {chat_session_id}, User: {current_user.id if current_user else 'Anonymous'}")
        
        # Save user message
        user_chat = ChatHistory(
            user_id=current_user.id if current_user else None,
            session_id=chat_session_id,
            message=user_message,
            is_user_message=True
        )
        db.session.add(user_chat)
        logger.debug(f"Added user message to session: {user_message[:50]}...")
        
        # Save AI response
        ai_chat = ChatHistory(
            user_id=current_user.id if current_user else None,
            session_id=chat_session_id,
            message=ai_response,
            is_user_message=False,
            ai_response=ai_response,
            backend_request=json.dumps(backend_request, ensure_ascii=False) if backend_request else None,
            backend_response=json.dumps(backend_response, ensure_ascii=False) if backend_response else None
        )
        db.session.add(ai_chat)
        logger.debug(f"Added AI response to session: {ai_response[:50]}...")
        
        db.session.commit()
        logger.info(f"✓ Successfully saved chat messages for session {chat_session_id}")
        return True
        
    except Exception as e:
        logger.error(f"✗ Failed to save chat message: {e}", exc_info=True)
        try:
            db.session.rollback()
        except Exception as rollback_error:
            logger.error(f"Failed to rollback transaction: {rollback_error}")
        return False

def get_chat_history(limit=50):
    """Get chat history for current session"""
    try:
        chat_session_id = get_or_create_chat_session()
        current_user = get_current_user()
        
        # Get chat history for current session
        query = ChatHistory.query.filter_by(session_id=chat_session_id)
        
        # If user is logged in, also get their previous sessions
        if current_user:
            query = query.filter(
                db.or_(
                    ChatHistory.session_id == chat_session_id,
                    ChatHistory.user_id == current_user.id
                )
            )
        
        # Order by creation time and limit
        history = query.order_by(ChatHistory.created_at.asc()).limit(limit).all()

        current_user = get_current_user()
        is_admin = bool(current_user and getattr(current_user, 'is_admin', None) and current_user.is_admin())

        enriched = []
        for chat in history:
            item = chat.to_dict()
            item['links'] = []

            # Rebuild product links for bot messages if we have backend payloads.
            if not chat.is_user_message and chat.backend_request and chat.backend_response:
                try:
                    backend_request_obj = json.loads(chat.backend_request)
                    backend_response_obj = json.loads(chat.backend_response)
                    item['links'] = _build_product_links(backend_request_obj, backend_response_obj, is_admin=is_admin)
                except Exception:
                    item['links'] = []

            enriched.append(item)

        return enriched
        
    except Exception as e:
        logger.error(f"Failed to get chat history: {e}")
        return []

def clear_chat_history():
    """Clear chat history for current session"""
    try:
        chat_session_id = get_or_create_chat_session()
        current_user = get_current_user()
        
        # Clear current session history
        ChatHistory.query.filter_by(session_id=chat_session_id).delete()
        
        # If user is logged in, also clear their history
        if current_user:
            ChatHistory.query.filter_by(user_id=current_user.id).delete()
        
        db.session.commit()
        logger.info(f"Cleared chat history for session {chat_session_id}")
        
    except Exception as e:
        logger.error(f"Failed to clear chat history: {e}")
        db.session.rollback()

# Disable CSRF for API endpoints
def disable_csrf_for_apis():
    """Disable CSRF protection for API endpoints"""
    if hasattr(current_app, 'csrf'):
        # Add API blueprint to exempt views
        current_app.csrf._exempt_views.add('chat_bp.chat_message')
        current_app.csrf._exempt_views.add('chat_bp.health_check')
        current_app.csrf._exempt_views.add('chat_bp.get_history')
        current_app.csrf._exempt_views.add('chat_bp.clear_history')

@chat_bp.route('/message', methods=['POST'])
@limiter.limit("10 per minute")
@no_csrf
def chat_message():
    """
    Handle chat message from user
    Expected JSON: {"message": "user message", "conversation_id": "optional"}
    """
    try:
        # Disable CSRF for this endpoint
        disable_csrf_for_apis()
        
        # Log request details for debugging
        logger.info(f"Request method: {request.method}")
        logger.info(f"Request headers: {dict(request.headers)}")
        logger.info(f"Request content type: {request.content_type}")
        logger.info(f"Request data: {request.get_data()}")
        
        data = request.get_json()
        logger.info(f"Parsed JSON data: {data}")
        
        if not data or 'message' not in data:
            logger.error("Missing message in request data")
            return jsonify({'error': 'Message is required'}), 400
        
        # Prefer a stable client-provided chat_session_id (from localStorage)
        # so the conversation survives navigation and logout/login.
        get_or_create_chat_session_from_request(data)

        user_message = data['message'].strip()
        if not user_message:
            return jsonify({'error': 'Message cannot be empty'}), 400
        
        # Log the incoming message for debugging
        logger.info(f"User message: {user_message}")
        
        # Initialize conversation
        messages = [
            {"role": "user", "content": user_message}
        ]
        
        # First AI call
        ai_response = chatbot.call_bedrock(messages)
        logger.info(f"First AI response: {ai_response[:200]}...")
        
        # Check if AI wants to query backend
        backend_request = chatbot.extract_backend_request(ai_response)
        backend_data = None
        
        if backend_request:
            logger.info(f"Backend request detected: {backend_request}")
            
            # Call backend API
            try:
                import requests
                backend_url = request.url_root + 'api/v1/backend/dispatch'
                backend_response = requests.post(
                    backend_url,
                    json=backend_request,
                    timeout=10
                )
                
                if backend_response.status_code == 200:
                    backend_data = backend_response.json()
                    logger.info(f"Backend response: {backend_data}")
                    
                    # Check if backend returned an error
                    if backend_data.get('status') == 'error':
                        final_response = f"Xin lỗi, {backend_data.get('message', 'không thể truy xuất dữ liệu')}. Vui lòng thử lại sau."
                        save_chat_message(user_message, final_response, backend_request, backend_data)
                        return jsonify({
                            'response': final_response,
                            'status': 'error'
                        })
                    elif backend_data.get('status') == 'not_found':
                        final_response = f"Không tìm thấy thông tin phù hợp. {backend_data.get('message', '')}"
                        save_chat_message(user_message, final_response, backend_request, backend_data)
                        return jsonify({
                            'response': final_response,
                            'status': 'not_found'
                        })
                    
                    # Add backend response to conversation
                    messages.append({"role": "assistant", "content": ai_response})
                    messages.append({
                        "role": "user", 
                        "content": f"BACKEND_RESPONSE_JSON: {json.dumps(backend_data, ensure_ascii=False)}"
                    })
                    
                    # Second AI call with backend data
                    final_response = chatbot.call_bedrock(messages)
                    logger.info(f"Final AI response: {final_response[:200]}...")

                    current_user = get_current_user()
                    is_admin = bool(current_user and getattr(current_user, 'is_admin', None) and current_user.is_admin())
                    links = _build_product_links(backend_request, backend_data, is_admin=is_admin)
                    
                    # Save chat message to database
                    save_chat_message(user_message, final_response, backend_request, backend_data)
                    
                    response_obj = jsonify({
                        'response': final_response,
                        'status': 'success',
                        'links': links
                    })
                    # Add cache-busting headers
                    response_obj.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
                    response_obj.headers['Pragma'] = 'no-cache'
                    response_obj.headers['Expires'] = '0'
                    return response_obj
                else:
                    logger.error(f"Backend API error: {backend_response.status_code}")
                    error_response = 'Xin lỗi, tôi gặp sự cố khi truy xuất dữ liệu. Vui lòng thử lại sau.'
                    save_chat_message(user_message, error_response, backend_request, None)
                    return jsonify({
                        'response': error_response,
                        'status': 'error'
                    })
                    
            except requests.RequestException as e:
                logger.error(f"Backend request failed: {e}")
                error_response = 'Xin lỗi, tôi gặp sự cố khi truy xuất dữ liệu. Vui lòng thử lại sau.'
                save_chat_message(user_message, error_response, backend_request, None)
                return jsonify({
                    'response': error_response,
                    'status': 'error'
                })
        else:
            # No backend request needed, return AI response directly
            logger.info(f"Direct AI response (no backend): {ai_response[:100]}...")
            
            # Save chat message to database
            save_chat_message(user_message, ai_response, None, None)
            
            response_obj = jsonify({
                'response': ai_response,
                'status': 'success',
                'links': []
            })
            # Add cache-busting headers
            response_obj.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
            response_obj.headers['Pragma'] = 'no-cache'
            response_obj.headers['Expires'] = '0'
            return response_obj
            
    except Exception as e:
        logger.error(f"Chat endpoint error: {e}")
        return jsonify({
            'response': 'Xin lỗi, tôi gặp sự cố kỹ thuật. Vui lòng thử lại sau hoặc liên hệ với chúng tôi để được hỗ trợ.',
            'status': 'error'
        }), 500

@chat_bp.route('/history', methods=['GET'])
@no_csrf
def get_history():
    """Get chat history for current session"""
    try:
        # Bind provided chat session id (if any) to this request
        get_or_create_chat_session_from_request(None)
        limit = request.args.get('limit', 50, type=int)
        history = get_chat_history(limit)
        
        return jsonify({
            'status': 'success',
            'history': history,
            'total': len(history)
        })
        
    except Exception as e:
        logger.error(f"Get history error: {e}")
        return jsonify({
            'status': 'error',
            'message': 'Không thể lấy lịch sử chat'
        }), 500

@chat_bp.route('/clear', methods=['POST'])
@no_csrf
def clear_history():
    """Clear chat history for current session"""
    try:
        data = request.get_json(silent=True) or None
        get_or_create_chat_session_from_request(data)
        clear_chat_history()
        return jsonify({
            'status': 'success',
            'message': 'Đã xóa lịch sử chat'
        })
        
    except Exception as e:
        logger.error(f"Clear history error: {e}")
        return jsonify({
            'status': 'error',
            'message': 'Không thể xóa lịch sử chat'
        }), 500

@chat_bp.route('/health', methods=['GET'])
@no_csrf
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy' if chatbot.bedrock_available else 'unhealthy',
        'service': 'chatbot',
        'bedrock_available': chatbot.bedrock_available,
        'message': 'AWS Bedrock Claude 3 Haiku service' if chatbot.bedrock_available else 'AWS Bedrock not available - check configuration'
    })

# Error handlers
@chat_bp.errorhandler(429)
def ratelimit_handler(e):
    return jsonify({
        'response': 'Bạn đã gửi quá nhiều tin nhắn. Vui lòng chờ một chút rồi thử lại.',
        'status': 'rate_limited'
    }), 429

@chat_bp.errorhandler(400)
def bad_request_handler(e):
    return jsonify({
        'response': 'Tin nhắn không hợp lệ. Vui lòng thử lại.',
        'status': 'error'
    }), 400

@chat_bp.errorhandler(500)
def internal_error_handler(e):
    return jsonify({
        'response': 'Xin lỗi, tôi gặp sự cố kỹ thuật. Vui lòng thử lại sau.',
        'status': 'error'
    }), 500