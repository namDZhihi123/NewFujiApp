"""Test review functionality by checking database state"""

import pymysql
from config import Config
from sqlalchemy.engine.url import make_url

def test_review_functionality():
    """Check orders that can be reviewed"""
    try:
        # Parse database URL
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
                print("=" * 80)
                print("KIỂM TRA CHỨC NĂNG ĐÁNH GIÁ SẢN PHẨM")
                print("=" * 80)
                
                # Check for orders that can be reviewed
                cursor.execute("""
                    SELECT 
                        o.id,
                        o.order_code,
                        o.status,
                        o.customer_name,
                        COUNT(oi.id) as total_items
                    FROM orders o
                    LEFT JOIN order_items oi ON o.id = oi.order_id
                    WHERE o.status IN ('fulfilled', 'completed')
                    GROUP BY o.id, o.order_code, o.status, o.customer_name
                    ORDER BY o.created_at DESC
                    LIMIT 5
                """)
                
                orders = cursor.fetchall()
                
                print(f"\n[1] Đơn hàng có thể đánh giá: {len(orders)} đơn")
                print("-" * 80)
                
                if orders:
                    for order in orders:
                        print(f"  • Order #{order['order_code']}")
                        print(f"    - Khách hàng: {order['customer_name']}")
                        print(f"    - Trạng thái: {order['status']}")
                        print(f"    - Số sản phẩm: {order['total_items']}")
                        
                        # Check reviews for this order
                        cursor.execute("""
                            SELECT 
                                pr.id,
                                pr.product_id,
                                pr.rating,
                                p.name as product_name
                            FROM product_reviews pr
                            JOIN products p ON pr.product_id = p.id
                            WHERE pr.order_id = %s
                        """, (order['id'],))
                        
                        reviews = cursor.fetchall()
                        if reviews:
                            print(f"    - Đã đánh giá: {len(reviews)} sản phẩm")
                            for review in reviews:
                                print(f"      ✓ {review['product_name']} - {review['rating']} sao")
                        else:
                            print(f"    - Chưa có đánh giá nào")
                        print()
                else:
                    print("  ⚠️ Không có đơn hàng nào đã hoàn thành")
                    print("\n  Hướng dẫn test:")
                    print("  1. Đặt một đơn hàng mới")
                    print("  2. Admin xác nhận đơn hàng")
                    print("  3. Cập nhật status thành 'fulfilled' hoặc 'completed'")
                    print("  4. Thử đánh giá sản phẩm từ trang đơn hàng")
                
                # Check table structure
                print("\n[2] Cấu trúc bảng product_reviews:")
                print("-" * 80)
                cursor.execute("""
                    SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE
                    FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = %s
                      AND TABLE_NAME = 'product_reviews'
                    ORDER BY ORDINAL_POSITION
                """, (db_url.database,))
                
                columns = cursor.fetchall()
                for col in columns:
                    nullable = "NULL" if col['IS_NULLABLE'] == 'YES' else "NOT NULL"
                    print(f"  {col['COLUMN_NAME']:20} {col['COLUMN_TYPE']:20} {nullable}")
                
                # Summary
                cursor.execute("SELECT COUNT(*) as count FROM product_reviews")
                total_reviews = cursor.fetchone()['count']
                
                cursor.execute("""
                    SELECT COUNT(*) as count 
                    FROM product_reviews 
                    WHERE order_id IS NOT NULL
                """)
                order_reviews = cursor.fetchone()['count']
                
                print("\n[3] Thống kê đánh giá:")
                print("-" * 80)
                print(f"  Tổng số đánh giá: {total_reviews}")
                print(f"  Đánh giá từ đơn hàng: {order_reviews}")
                print(f"  Đánh giá từ trang sản phẩm: {total_reviews - order_reviews}")
                
                print("\n" + "=" * 80)
                print("✅ HOÀN THÀNH KIỂM TRA")
                print("=" * 80)
                print("\nCách test:")
                print("1. Truy cập http://localhost:5000")
                print("2. Đăng nhập")
                print("3. Vào 'Đơn hàng của tôi'")
                print("4. Click vào đơn hàng đã hoàn thành (status: fulfilled/completed)")
                print("5. Nhấn nút 'Đánh giá' bên cạnh sản phẩm")
                print("6. Chọn số sao và nhập nhận xét")
                print("7. Gửi đánh giá")
                print()
                
    except Exception as e:
        print(f"❌ Lỗi: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    test_review_functionality()
