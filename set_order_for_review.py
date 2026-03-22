"""Helper script to set an order to completed status for testing reviews"""

import pymysql
from config import Config
from sqlalchemy.engine.url import make_url

def set_order_completed(order_code):
    """Set an order to completed status"""
    try:
        db_url = make_url(Config.SQLALCHEMY_DATABASE_URI)
        
        connection = pymysql.connect(
            host=db_url.host or 'localhost',
            user=db_url.username or 'root',
            password=db_url.password or '',
            database=db_url.database,
            charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor
        )
        
        with connection:
            with connection.cursor() as cursor:
                # Check if order exists
                cursor.execute("""
                    SELECT id, order_code, status, customer_name
                    FROM orders
                    WHERE order_code = %s
                """, (order_code,))
                
                order = cursor.fetchone()
                
                if not order:
                    print(f"❌ Không tìm thấy đơn hàng #{order_code}")
                    return
                
                print(f"Đơn hàng: #{order['order_code']}")
                print(f"Khách hàng: {order['customer_name']}")
                print(f"Trạng thái hiện tại: {order['status']}")
                
                if order['status'] == 'completed':
                    print("✅ Đơn hàng đã ở trạng thái 'completed'")
                else:
                    # Update status
                    cursor.execute("""
                        UPDATE orders
                        SET status = 'completed'
                        WHERE id = %s
                    """, (order['id'],))
                    connection.commit()
                    print("✅ Đã cập nhật trạng thái thành 'completed'")
                
                # Show order items
                cursor.execute("""
                    SELECT product_name, qty, unit_price
                    FROM order_items
                    WHERE order_id = %s
                """, (order['id'],))
                
                items = cursor.fetchall()
                print(f"\nSản phẩm trong đơn ({len(items)} items):")
                for item in items:
                    print(f"  • {item['product_name']} x{item['qty']} - {int(item['unit_price']):,}đ")
                
                print(f"\nBạn có thể đánh giá đơn hàng này tại:")
                print(f"http://localhost:5000/orders/{order_code}")
                
    except Exception as e:
        print(f"❌ Lỗi: {e}")
        import traceback
        traceback.print_exc()

def list_recent_orders():
    """List recent orders"""
    try:
        db_url = make_url(Config.SQLALCHEMY_DATABASE_URI)
        
        connection = pymysql.connect(
            host=db_url.host or 'localhost',
            user=db_url.username or 'root',
            password=db_url.password or '',
            database=db_url.database,
            charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor
        )
        
        with connection:
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT order_code, status, customer_name, created_at
                    FROM orders
                    ORDER BY created_at DESC
                    LIMIT 10
                """)
                
                orders = cursor.fetchall()
                print("\nĐơn hàng gần đây:")
                print("-" * 80)
                for order in orders:
                    print(f"#{order['order_code']:12} | {order['status']:12} | {order['customer_name']}")
                
    except Exception as e:
        print(f"❌ Lỗi: {e}")

if __name__ == '__main__':
    import sys
    
    if len(sys.argv) < 2:
        print("Sử dụng: python set_order_for_review.py <order_code>")
        print("\nVí dụ: python set_order_for_review.py FJ-XG8UT4")
        list_recent_orders()
    else:
        order_code = sys.argv[1]
        set_order_completed(order_code)
