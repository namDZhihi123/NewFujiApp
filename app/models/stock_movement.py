"""Stock Movement model"""

from app.extensions import db
from datetime import datetime
import enum


class MovementType(str, enum.Enum):
    """Movement type enum"""
    IN = 'in'
    OUT = 'out'


class MovementReason(str, enum.Enum):
    """Movement reason enum"""
    PURCHASE = 'purchase'      # Nhập từ NCC
    SALE = 'sale'              # Xuất bán (đơn hàng)
    RETURN = 'return'          # Trả hàng
    ADJUSTMENT = 'adjustment'  # Điều chỉnh/kiểm kê
    WASTE = 'waste'            # Hư hỏng/hủy


class StockMovement(db.Model):
    """Stock movement model mapping to stock_movements table"""
    __tablename__ = 'stock_movements'
    
    id = db.Column(db.BigInteger, primary_key=True, autoincrement=True)
    product_id = db.Column(db.BigInteger, db.ForeignKey('products.id', ondelete='CASCADE'), nullable=False)
    movement_type = db.Column(db.Enum('in', 'out', name='movement_type_enum'), nullable=False)
    reason = db.Column(db.Enum('purchase', 'sale', 'return', 'adjustment', 'waste', name='movement_reason_enum'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    supplier_id = db.Column(db.BigInteger, db.ForeignKey('suppliers.id', ondelete='SET NULL'), nullable=True)
    origin_country = db.Column(db.String(100), nullable=True)
    unit_cost = db.Column(db.Numeric(12, 2), nullable=True)
    reference_code = db.Column(db.String(50), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    
    # Relationships
    product = db.relationship('Product', backref=db.backref('stock_movements', lazy='dynamic'))
    
    def __repr__(self):
        return f'<StockMovement {self.id} - {self.movement_type} {self.quantity}>'
    
    @property
    def movement_type_display(self):
        """Get display name for movement type"""
        return 'Nhập' if self.movement_type == 'in' else 'Xuất'
    
    @property
    def reason_display(self):
        """Get display name for reason"""
        reasons = {
            'purchase': 'Nhập từ NCC',
            'sale': 'Đã bán',
            'return': 'Trả hàng',
            'adjustment': 'Điều chỉnh',
            'waste': 'Hư hỏng/Hủy'
        }
        return reasons.get(self.reason, str(self.reason))
    
    def get_remaining_stock(self):
        """Calculate remaining stock after this movement"""
        from app.extensions import db
        from sqlalchemy import func
        
        # Get all movements for this product up to and including this one
        all_movements = db.session.query(StockMovement)\
            .filter(
                StockMovement.product_id == self.product_id,
                StockMovement.created_at <= self.created_at,
                StockMovement.id <= self.id
            ).order_by(StockMovement.created_at, StockMovement.id).all()
        
        if not all_movements:
            return 0
        
        # Calculate cumulative stock
        remaining = 0
        for movement in all_movements:
            if movement.movement_type == 'in':
                remaining += movement.quantity
            else:
                remaining -= movement.quantity
        
        return max(0, remaining)  # Return 0 if negative
    
    def to_dict(self):
        """Convert to dictionary"""
        return {
            'id': self.id,
            'product_id': self.product_id,
            'product_name': self.product.name if self.product else None,
            'movement_type': self.movement_type,
            'movement_type_display': self.movement_type_display,
            'reason': self.reason,
            'reason_display': self.reason_display,
            'quantity': self.quantity,
            'supplier_id': self.supplier_id,
            'supplier_name': self.supplier.name if self.supplier else None,
            'origin_country': self.origin_country,
            'unit_cost': float(self.unit_cost) if self.unit_cost else None,
            'reference_code': self.reference_code,
            'notes': self.notes,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
