"""
Fix expired sales by updating dates
"""
import pymysql
from datetime import datetime, timedelta

def fix_expired_sales():
    """Fix expired sales by extending dates"""
    try:
        connection = pymysql.connect(
            host='localhost',
            user='root',
            password='',
            database='fuji',
            charset='utf8mb4'
        )
        
        print("="*80)
        print("SỬA LỖI SALE HẾT HẠN")
        print("="*80)
        
        cursor = connection.cursor()
        
        # Set new sale dates: today + 90 days
        today = datetime.utcnow()
        future_date = today + timedelta(days=90)
        
        print(f"\nNgày hiện tại: {today}")
        print(f"Nâng cấp sale_end đến: {future_date}")
        
        # Fix all expired or inactive sales
        sql = """
        UPDATE products 
        SET 
            sale_active = 1,
            sale_start = %s,
            sale_end = %s
        WHERE is_active = 1 
        AND sale_price IS NOT NULL
        """
        
        cursor.execute(sql, (today, future_date))
        fixed = cursor.rowcount
        connection.commit()
        
        print(f"\n✓ Đã cập nhật {fixed} sản phẩm")
        
        # Verify the fix
        print("\nKiểm tra kết quả:")
        cursor.execute("""
            SELECT id, name, price, sale_price, sale_active, sale_end
            FROM products 
            WHERE is_active = 1 AND sale_price IS NOT NULL
            LIMIT 5
        """)
        
        results = cursor.fetchall()
        print(f"\n{'ID':<5} {'Tên':<25} {'Giá':<12} {'Sale':<12} {'Active':<8} {'Sale End':<20}")
        print("-"*80)
        
        for row in results:
            name_short = (row[1][:23] + '..') if len(row[1]) > 25 else row[1]
            print(f"{row[0]:<5} {name_short:<25} {float(row[2]):<12.0f} {float(row[3]):<12.0f} {row[4]:<8} {str(row[5]):<20}")
        
        print("\n" + "="*80)
        print("✅ HOÀN TẤT!")
        print("="*80)
        print("\nTất cả sản phẩm sale bây giờ:")
        print("  - sale_active = 1 (được bật)")
        print("  - sale_end = " + str(future_date))
        print("\nGiá sẽ ổn định trên trang chi tiết sản phẩm!")
        print("Hãy reload trang (Ctrl+F5) để thấy giá sale được áp dụng.")
        
        cursor.close()
        connection.close()
        return True
        
    except Exception as e:
        print(f"❌ Lỗi: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    fix_expired_sales()
