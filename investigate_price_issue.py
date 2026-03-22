"""
Detailed price investigation script
"""
import pymysql
from datetime import datetime

def investigate_prices():
    """Investigate why prices are jumping"""
    try:
        connection = pymysql.connect(
            host='localhost',
            user='root',
            password='',
            database='fuji',
            charset='utf8mb4'
        )
        
        print("="*80)
        print("CHI TIẾT ĐIỀU TRA GIÁ SẢN PHẨM")
        print("="*80)
        
        cursor = connection.cursor()
        
        # Get detailed info for products with issues
        cursor.execute("""
            SELECT id, name, price, sale_price, sale_active, sale_start, sale_end 
            FROM products 
            WHERE is_active = 1 AND sale_price IS NOT NULL
            LIMIT 10
        """)
        
        products = cursor.fetchall()
        
        print(f"\nTổng cộng: {len(products)} sản phẩm có sale_price\n")
        print(f"{'ID':<5} {'Tên':<25} {'Giá':<12} {'Sale':<12} {'Active':<8} {'Ngày bắt đầu':<20} {'Ngày kết thúc':<20}")
        print("-"*110)
        
        current_time = datetime.utcnow()
        
        for row in products:
            product_id, name, price, sale_price, sale_active, sale_start, sale_end = row
            
            # Determine expected price
            expected_price = price
            reason = "NO SALE"
            
            if sale_price and sale_active == 1:
                if (sale_start is None or sale_start <= current_time) and \
                   (sale_end is None or sale_end >= current_time):
                    expected_price = sale_price
                    reason = "ON SALE"
                else:
                    if sale_start and sale_start > current_time:
                        reason = "FUTURE SALE"
                    elif sale_end and sale_end < current_time:
                        reason = "EXPIRED SALE"
            elif sale_price and sale_active == 0:
                reason = "INACTIVE SALE"
            
            name_short = (name[:23] + '..') if len(name) > 25 else name
            
            print(f"{product_id:<5} {name_short:<25} {float(price):<12.0f} {str(sale_price):<12} {sale_active:<8} {str(sale_start):<20} {str(sale_end):<20} [{reason}]")
        
        # Show issue count
        print("\n" + "="*80)
        print("PHÂN TÍCH VẤN ĐỀ")
        print("="*80)
        
        cursor.execute("""
            SELECT COUNT(*) FROM products 
            WHERE is_active = 1 AND sale_price IS NOT NULL AND sale_active = 0
        """)
        inactive_sales = cursor.fetchone()[0]
        print(f"\n✗ Sản phẩm có sale_price nhưng sale_active = 0: {inactive_sales}")
        
        cursor.execute("""
            SELECT COUNT(*) FROM products 
            WHERE is_active = 1 AND sale_price IS NOT NULL AND sale_active = 1
            AND sale_start > NOW()
        """)
        future_sales = cursor.fetchone()[0]
        print(f"✗ Sản phẩm sale chưa bắt đầu (future): {future_sales}")
        
        cursor.execute("""
            SELECT COUNT(*) FROM products 
            WHERE is_active = 1 AND sale_price IS NOT NULL AND sale_active = 1
            AND sale_end < NOW()
        """)
        expired_sales = cursor.fetchone()[0]
        print(f"✗ Sản phẩm sale đã hết hạn (expired): {expired_sales}")
        
        # Solution
        print("\n" + "="*80)
        print("GIẢI PHÁP")
        print("="*80)
        
        if inactive_sales > 0:
            print(f"\n[1] Sửa {inactive_sales} sản phẩm bằng cách bật sale_active...")
            cursor.execute("""
                UPDATE products 
                SET sale_active = 1 
                WHERE is_active = 1 AND sale_price IS NOT NULL AND sale_active = 0
                AND sale_start IS NULL AND sale_end IS NULL
            """)
            fixed = cursor.rowcount
            print(f"    ✓ Đã sửa {fixed} sản phẩm")
            connection.commit()
        
        if future_sales > 0:
            print(f"\n[2] Sửa {future_sales} sản phẩm sale chưa bắt đầu...")
            cursor.execute("""
                UPDATE products 
                SET sale_active = 0 
                WHERE is_active = 1 AND sale_price IS NOT NULL 
                AND sale_start > NOW()
            """)
            fixed = cursor.rowcount
            print(f"    ✓ Đã sửa {fixed} sản phẩm")
            connection.commit()
        
        if expired_sales > 0:
            print(f"\n[3] Sửa {expired_sales} sản phẩm sale đã hết hạn...")
            cursor.execute("""
                UPDATE products 
                SET sale_active = 0 
                WHERE is_active = 1 AND sale_price IS NOT NULL 
                AND sale_end < NOW()
            """)
            fixed = cursor.rowcount
            print(f"    ✓ Đã sửa {fixed} sản phẩm")
            connection.commit()
        
        print("\n✅ Hoàn tất! Giá sản phẩm bây giờ sẽ ổn định.")
        
        cursor.close()
        connection.close()
        return True
        
    except Exception as e:
        print(f"❌ Lỗi: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    investigate_prices()
