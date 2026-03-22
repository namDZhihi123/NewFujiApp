"""Stock service for inventory management"""

from app.repositories.stock_repo import stock_repo
from app.repositories.stock_movement_repo import stock_movement_repo
from app.repositories.supplier_repo import supplier_repo
from app.models.product import Product, ProductStock
from app.models.order import Order, OrderItem
from app.models.stock_movement import StockMovement
from app.extensions import db
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from sqlalchemy import func


class OutOfStockError(Exception):
    """Raised when product is out of stock"""
    def __init__(self, product_id: int, requested: int, available: int):
        self.product_id = product_id
        self.requested = requested
        self.available = available
        super().__init__(f"Product {product_id}: requested {requested}, available {available}")


class StockService:
    """Service for stock management"""
    
    def check_availability(self, product_id: int, qty: int) -> bool:
        """Check if requested quantity is available"""
        stock = stock_repo.get_by_product_id(product_id)
        return stock and stock.qty_on_hand >= qty
    
    def reserve_stock(self, product_id: int, qty: int, order_code: str = None):
        """Reserve stock for order (decrease quantity) and create stock movement"""
        # Create stock movement record (this also decreases stock)
        notes = f"Khách hàng đã mua hàng (Đơn hàng {order_code})" if order_code else "Khách hàng đã mua hàng"
        movement = stock_movement_repo.create_stock_out(
            product_id=product_id,
            quantity=qty,
            reason='sale',
            reference_code=order_code,
            notes=notes
        )
        
        if not movement:
            # Stock not available
            stock = stock_repo.get_by_product_id(product_id)
            available = stock.qty_on_hand if stock else 0
            raise OutOfStockError(product_id, qty, available)

    def sync_missing_sale_movements_from_orders(self) -> Dict:
        """Backfill missing sale movements from historical orders without changing stock quantity"""
        created_count = 0
        skipped_count = 0

        try:
            historical_sales = db.session.query(
                Order.order_code,
                Order.created_at,
                OrderItem.product_id,
                func.sum(OrderItem.qty).label('total_qty')
            ).join(
                OrderItem, OrderItem.order_id == Order.id
            ).filter(
                Order.status != 'cancelled'
            ).group_by(
                Order.order_code,
                Order.created_at,
                OrderItem.product_id
            ).all()

            for row in historical_sales:
                existing = db.session.query(StockMovement.id).filter(
                    StockMovement.product_id == row.product_id,
                    StockMovement.movement_type == 'out',
                    StockMovement.reason == 'sale',
                    StockMovement.reference_code == row.order_code
                ).first()

                if existing:
                    skipped_count += 1
                    continue

                movement = StockMovement(
                    product_id=row.product_id,
                    movement_type='out',
                    reason='sale',
                    quantity=int(row.total_qty or 0),
                    reference_code=row.order_code,
                    notes=f"Khách hàng đã mua hàng (Đơn hàng {row.order_code})",
                    created_at=row.created_at or datetime.utcnow()
                )
                db.session.add(movement)
                created_count += 1

            if created_count > 0:
                db.session.commit()

            return {
                'created': created_count,
                'skipped': skipped_count,
                'total_historical_rows': len(historical_sales)
            }
        except Exception:
            db.session.rollback()
            return {
                'created': 0,
                'skipped': 0,
                'total_historical_rows': 0
            }
    
    def release_stock(self, product_id: int, qty: int, order_code: str = None):
        """Release reserved stock (increase quantity) and create stock movement"""
        # Create stock movement for return/adjustment
        notes = f"Hoàn trả từ đơn hàng {order_code}" if order_code else "Hoàn trả kho"
        stock_movement_repo.create_stock_in(
            product_id=product_id,
            quantity=qty,
            reason='return',
            reference_code=order_code,
            notes=notes
        )
    
    def restore_stock(self, product_id: int, qty: int, order_code: str = None):
        """Restore stock when order is cancelled (same as release_stock)"""
        self.release_stock(product_id, qty, order_code)
    
    def update_stock(self, product_id: int, qty: int) -> Dict:
        """Update stock quantity (admin function)"""
        stock = stock_repo.set_stock(product_id, qty)
        db.session.commit()
        
        return {
            'product_id': product_id,
            'qty_on_hand': qty,
            'in_stock': qty > 0
        }
    
    def get_stock_info(self, product_id: int) -> Dict:
        """Get stock information for a product"""
        stock = stock_repo.get_by_product_id(product_id)
        
        if not stock:
            return {
                'product_id': product_id,
                'qty_on_hand': 0,
                'in_stock': False
            }
        
        return stock.to_dict()
    
    def bulk_check_availability(self, items: list) -> Dict:
        """Check availability for multiple items"""
        results = {}
        
        for item in items:
            product_id = item['product_id']
            qty = item['qty']
            
            stock = stock_repo.get_by_product_id(product_id)
            available = stock.qty_on_hand if stock else 0
            
            results[product_id] = {
                'requested': qty,
                'available': available,
                'sufficient': available >= qty
            }
        
        return results
    
    # ============================================
    # INVENTORY MANAGEMENT METHODS
    # ============================================
    
    def stock_in(self, product_id: int, quantity: int, supplier_id: int = None,
                 origin_country: str = None, unit_cost: float = None,
                 notes: str = None, movement_date: datetime = None) -> Dict:
        """Import stock from supplier"""
        movement = stock_movement_repo.create_stock_in(
            product_id=product_id,
            quantity=quantity,
            reason='purchase',
            supplier_id=supplier_id,
            origin_country=origin_country,
            unit_cost=unit_cost,
            notes=notes,
            movement_date=movement_date
        )
        db.session.commit()
        return movement.to_dict()
    
    def stock_out(self, product_id: int, quantity: int, reason: str = 'waste',
                  notes: str = None, movement_date: datetime = None) -> Optional[Dict]:
        """Export stock (waste/adjustment)"""
        movement = stock_movement_repo.create_stock_out(
            product_id=product_id,
            quantity=quantity,
            reason=reason,
            notes=notes,
            movement_date=movement_date
        )
        if movement:
            db.session.commit()
            return movement.to_dict()
        return None
    
    def get_movement_history(self, product_id: int = None, movement_type: str = None,
                             reason: str = None, supplier_id: int = None,
                             start_date: datetime = None, end_date: datetime = None,
                             page: int = 1, per_page: int = 20) -> Dict:
        """Get filtered stock movement history"""
        return stock_movement_repo.get_filtered(
            product_id=product_id,
            movement_type=movement_type,
            reason=reason,
            supplier_id=supplier_id,
            start_date=start_date,
            end_date=end_date,
            page=page,
            per_page=per_page
        )
    
    def get_inventory_statistics(self, start_date: datetime = None, 
                                  end_date: datetime = None) -> Dict:
        """Get inventory statistics"""
        stats = stock_movement_repo.get_statistics(start_date, end_date)
        
        # Enrich with product and supplier names
        from app.models import Product
        from app.models.supplier import Supplier
        
        # Top products
        enriched_products = []
        for product_id, total_qty in stats['top_products_in']:
            product = Product.query.get(product_id)
            if product:
                enriched_products.append({
                    'product_id': product_id,
                    'product_name': product.name,
                    'total_qty': int(total_qty)
                })
        stats['top_products_in'] = enriched_products
        
        # Top suppliers
        enriched_suppliers = []
        for supplier_id, total_qty in stats['top_suppliers']:
            supplier = Supplier.query.get(supplier_id)
            if supplier:
                enriched_suppliers.append({
                    'supplier_id': supplier_id,
                    'supplier_name': supplier.name,
                    'total_qty': int(total_qty)
                })
        stats['top_suppliers'] = enriched_suppliers
        
        # By country
        enriched_countries = []
        for country, total_qty in stats['by_country']:
            if country:
                enriched_countries.append({
                    'country': country,
                    'total_qty': int(total_qty)
                })
        stats['by_country'] = enriched_countries
        
        # Low stock products
        low_stock = ProductStock.query.filter(ProductStock.qty_on_hand < 10)\
            .join(Product).order_by(ProductStock.qty_on_hand).limit(10).all()
        stats['low_stock'] = [{
            'product_id': s.product_id,
            'product_name': s.product.name,
            'qty_on_hand': s.qty_on_hand
        } for s in low_stock]
        
        return stats


# Global instance
stock_service = StockService()