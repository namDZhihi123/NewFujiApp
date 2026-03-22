"""Stock Movement repository"""

from app.repositories import BaseRepository
from app.models.stock_movement import StockMovement, MovementType, MovementReason
from app.models.product import ProductStock
from app.extensions import db
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from sqlalchemy import func, and_


class StockMovementRepository(BaseRepository):
    """Repository for StockMovement operations"""
    
    def __init__(self, db_session=None):
        super().__init__(StockMovement)
        self.db_session = db_session
    
    def get_by_product(self, product_id: int, limit: int = 50) -> List[StockMovement]:
        """Get movements for a specific product"""
        return self.model.query.filter_by(product_id=product_id)\
            .order_by(self.model.created_at.desc())\
            .limit(limit).all()
    
    def get_recent(self, days: int = 30, limit: int = 100) -> List[StockMovement]:
        """Get recent movements"""
        since = datetime.utcnow() - timedelta(days=days)
        return self.model.query.filter(self.model.created_at >= since)\
            .order_by(self.model.created_at.desc())\
            .limit(limit).all()
    
    def get_filtered(self, product_id: int = None, movement_type: str = None,
                     reason: str = None, supplier_id: int = None,
                     start_date: datetime = None, end_date: datetime = None,
                     page: int = 1, per_page: int = 20) -> Dict[str, Any]:
        """Get filtered movements with pagination"""
        query = self.model.query
        
        if product_id:
            query = query.filter_by(product_id=product_id)
        if movement_type:
            query = query.filter_by(movement_type=movement_type)
        if reason:
            query = query.filter_by(reason=reason)
        if supplier_id:
            query = query.filter_by(supplier_id=supplier_id)
        if start_date:
            query = query.filter(self.model.created_at >= start_date)
        if end_date:
            query = query.filter(self.model.created_at <= end_date)
        
        query = query.order_by(self.model.created_at.desc())
        
        # Pagination
        total = query.count()
        items = query.offset((page - 1) * per_page).limit(per_page).all()
        
        return {
            'items': items,
            'total': total,
            'page': page,
            'per_page': per_page,
            'pages': (total + per_page - 1) // per_page
        }
    
    def create_stock_in(self, product_id: int, quantity: int, reason: str = 'purchase',
                        supplier_id: int = None, origin_country: str = None,
                        unit_cost: float = None, reference_code: str = None,
                        notes: str = None, movement_date: datetime = None) -> StockMovement:
        """Create stock in movement and update product_stock"""
        movement = StockMovement(
            product_id=product_id,
            movement_type='in',
            reason=reason,
            quantity=quantity,
            supplier_id=supplier_id,
            origin_country=origin_country,
            unit_cost=unit_cost,
            reference_code=reference_code,
            notes=notes
        )
        
        # Set movement date if provided, otherwise use current time
        if movement_date:
            movement.created_at = movement_date
        
        db.session.add(movement)
        
        # Update product_stock
        stock = ProductStock.query.filter_by(product_id=product_id).first()
        if stock:
            stock.qty_on_hand += quantity
        else:
            stock = ProductStock(product_id=product_id, qty_on_hand=quantity)
            db.session.add(stock)
        
        db.session.flush()
        return movement
    
    def create_stock_out(self, product_id: int, quantity: int, reason: str = 'waste',
                         reference_code: str = None, notes: str = None,
                         movement_date: datetime = None) -> Optional[StockMovement]:
        """Create stock out movement and update product_stock"""
        # Check available stock
        stock = ProductStock.query.filter_by(product_id=product_id).first()
        if not stock or stock.qty_on_hand < quantity:
            return None
        
        movement = StockMovement(
            product_id=product_id,
            movement_type='out',
            reason=reason,
            quantity=quantity,
            reference_code=reference_code,
            notes=notes
        )
        
        # Set movement date if provided, otherwise use current time
        if movement_date:
            movement.created_at = movement_date
        
        db.session.add(movement)
        
        # Update product_stock
        stock.qty_on_hand -= quantity
        
        db.session.flush()
        return movement
    
    def get_statistics(self, start_date: datetime = None, end_date: datetime = None) -> Dict[str, Any]:
        """Get stock movement statistics"""
        if not start_date:
            start_date = datetime.utcnow() - timedelta(days=30)
        if not end_date:
            end_date = datetime.utcnow()
        
        # Total IN
        total_in = db.session.query(func.sum(StockMovement.quantity))\
            .filter(
                StockMovement.movement_type == 'in',
                StockMovement.created_at.between(start_date, end_date)
            ).scalar() or 0
        
        # Total IN value
        total_in_value = db.session.query(
            func.sum(StockMovement.quantity * StockMovement.unit_cost)
        ).filter(
            StockMovement.movement_type == 'in',
            StockMovement.created_at.between(start_date, end_date),
            StockMovement.unit_cost.isnot(None)
        ).scalar() or 0
        
        # Total OUT (excluding sales - sales come from order_items)
        total_out = db.session.query(func.sum(StockMovement.quantity))\
            .filter(
                StockMovement.movement_type == 'out',
                StockMovement.reason != 'sale',
                StockMovement.created_at.between(start_date, end_date)
            ).scalar() or 0
        
        # Waste/damage
        total_waste = db.session.query(func.sum(StockMovement.quantity))\
            .filter(
                StockMovement.reason == 'waste',
                StockMovement.created_at.between(start_date, end_date)
            ).scalar() or 0
        
        # Top products imported
        top_products_in = db.session.query(
            StockMovement.product_id,
            func.sum(StockMovement.quantity).label('total_qty')
        ).filter(
            StockMovement.movement_type == 'in',
            StockMovement.created_at.between(start_date, end_date)
        ).group_by(StockMovement.product_id)\
         .order_by(func.sum(StockMovement.quantity).desc())\
         .limit(5).all()
        
        # Top suppliers
        top_suppliers = db.session.query(
            StockMovement.supplier_id,
            func.sum(StockMovement.quantity).label('total_qty')
        ).filter(
            StockMovement.movement_type == 'in',
            StockMovement.supplier_id.isnot(None),
            StockMovement.created_at.between(start_date, end_date)
        ).group_by(StockMovement.supplier_id)\
         .order_by(func.sum(StockMovement.quantity).desc())\
         .limit(5).all()
        
        # By origin country
        by_country = db.session.query(
            StockMovement.origin_country,
            func.sum(StockMovement.quantity).label('total_qty')
        ).filter(
            StockMovement.movement_type == 'in',
            StockMovement.origin_country.isnot(None),
            StockMovement.created_at.between(start_date, end_date)
        ).group_by(StockMovement.origin_country)\
         .order_by(func.sum(StockMovement.quantity).desc()).all()
        
        return {
            'total_in': int(total_in),
            'total_in_value': float(total_in_value),
            'total_out': int(total_out),
            'total_waste': int(total_waste),
            'top_products_in': top_products_in,
            'top_suppliers': top_suppliers,
            'by_country': by_country,
            'start_date': start_date,
            'end_date': end_date
        }


# Global instance
stock_movement_repo = StockMovementRepository()
