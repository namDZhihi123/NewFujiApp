"""
Decorator to disable CSRF for specific routes
"""

from functools import wraps
from flask import request, current_app

def no_csrf(f):
    """Decorator to disable CSRF for a specific route"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Add current endpoint to exempt views
        if hasattr(current_app, 'csrf'):
            # Add both function name and full endpoint name
            current_app.csrf._exempt_views.add(f.__name__)
            if hasattr(request, 'endpoint') and request.endpoint:
                current_app.csrf._exempt_views.add(request.endpoint)
        return f(*args, **kwargs)
    return decorated_function
