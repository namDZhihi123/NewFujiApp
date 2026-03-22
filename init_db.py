#!/usr/bin/env python3
"""
Database initialization script for FujiShop
"""
import os
import sys

# Add the app directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import create_app
from app.extensions import db
from app.models import *
from app.models.user import User
from app.utils.db_migrations import ensure_orders_momo_columns, ensure_products_schema, ensure_inventory_tables
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def init_database():
    """Initialize database connection and models"""
    try:
        # Create Flask app
        app = create_app()
        
        with app.app_context():
            # Create all tables
            logger.info("Creating database tables...")
            db.create_all()

            # Ensure schema compatibility for older DBs
            ensure_orders_momo_columns()
            ensure_products_schema()
            ensure_inventory_tables()
            
            logger.info("Database initialization completed successfully!")
            logger.info("Available tables:")
            
            # List available tables
            for table_name in db.metadata.tables.keys():
                logger.info(f"  - {table_name}")
                
            return True
            
    except Exception as e:
        logger.error(f"Database initialization failed: {str(e)}")
        return False

if __name__ == '__main__':
    success = init_database()
    sys.exit(0 if success else 1)