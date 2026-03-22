"""Add sample stock data"""
from app import create_app
from app.models import Product
from app.models.product import ProductStock
from app.models.stock_movement import StockMovement, MovementType, MovementReason
from app.models.supplier import Supplier
from app.extensions import db
from datetime import datetime, timedelta
import random

app = create_app()

with app.app_context():
    print("Adding sample stock data...")
    
    # Get all active products
    products = Product.query.filter_by(is_active=True).all()
    if not products:
        print("No products found. Please add products first.")
        exit()
    
    # Get suppliers
    suppliers = Supplier.query.filter_by(is_active=True).all()
    if not suppliers:
        print("No suppliers found. Please add suppliers first.")
        exit()
    
    print(f"Found {len(products)} products and {len(suppliers)} suppliers")
    
    # Add stock for each product
    stock_count = 0
    movement_count = 0
    
    for product in products:
        # Check if stock already exists
        existing_stock = ProductStock.query.filter_by(product_id=product.id).first()
        
        if not existing_stock:
            # Create stock record with random quantity
            qty = random.randint(10, 100)
            stock = ProductStock(
                product_id=product.id,
                qty_on_hand=qty
            )
            db.session.add(stock)
            stock_count += 1
            
            # Create initial stock-in movement
            supplier = random.choice(suppliers)
            movement = StockMovement(
                product_id=product.id,
                movement_type=MovementType.IN,
                quantity=qty,
                supplier_id=supplier.id,
                origin_country=supplier.country,
                unit_cost=product.cost_price if product.cost_price else product.price * 0.6,
                reason=MovementReason.PURCHASE,
                notes=f"Nhập kho ban đầu từ {supplier.name}",
                created_at=datetime.utcnow() - timedelta(days=random.randint(1, 30))
            )
            db.session.add(movement)
            movement_count += 1
            
            # Add some random stock movements in history
            num_movements = random.randint(2, 5)
            for i in range(num_movements):
                days_ago = random.randint(1, 25)
                qty_change = random.randint(5, 30)
                
                if random.choice([True, False]):
                    # Stock IN
                    movement = StockMovement(
                        product_id=product.id,
                        movement_type=MovementType.IN,
                        quantity=qty_change,
                        supplier_id=random.choice(suppliers).id,
                        origin_country=random.choice(['Việt Nam', 'Mỹ', 'Nhật Bản', 'Úc']),
                        unit_cost=product.cost_price if product.cost_price else product.price * 0.6,
                        reason=MovementReason.PURCHASE,
                        notes=f"Nhập bổ sung",
                        created_at=datetime.utcnow() - timedelta(days=days_ago)
                    )
                else:
                    # Stock OUT (waste/adjustment)
                    reasons = [MovementReason.WASTE, MovementReason.DAMAGE, MovementReason.ADJUSTMENT]
                    movement = StockMovement(
                        product_id=product.id,
                        movement_type=MovementType.OUT,
                        quantity=min(qty_change, 10),  # Less for waste
                        reason=random.choice(reasons),
                        notes=f"Hư hỏng/Điều chỉnh",
                        created_at=datetime.utcnow() - timedelta(days=days_ago)
                    )
                
                db.session.add(movement)
                movement_count += 1
    
    # Commit all changes
    db.session.commit()
    
    print(f"\n✅ Successfully added:")
    print(f"   - {stock_count} stock records")
    print(f"   - {movement_count} stock movements")
    
    # Display summary
    print("\nStock summary:")
    total_qty = db.session.query(db.func.sum(ProductStock.qty_on_hand)).scalar() or 0
    in_stock = ProductStock.query.filter(ProductStock.qty_on_hand > 0).count()
    out_of_stock = ProductStock.query.filter(ProductStock.qty_on_hand == 0).count()
    
    print(f"   - Total products with stock: {in_stock}")
    print(f"   - Out of stock: {out_of_stock}")
    print(f"   - Total quantity: {total_qty}")
    
    print("\nRecent movements:")
    recent = StockMovement.query.order_by(StockMovement.created_at.desc()).limit(5).all()
    for m in recent:
        print(f"   - {m.movement_type.value.upper()}: {m.quantity} x {m.product.name if m.product else 'N/A'}")
