"""
Fix the view by adding sale_active check
"""
import pymysql

def fix_view():
    """Fix the view to include sale_active check"""
    try:
        connection = pymysql.connect(
            host='localhost',
            user='root',
            password='',
            database='fuji',
            charset='utf8mb4'
        )
        
        print("="*100)
        print("SỬA VIEW v_products_effective_price")
        print("="*100)
        
        cursor = connection.cursor()
        
        # Drop existing view
        print("\nXóa view cũ...")
        try:
            cursor.execute("DROP VIEW IF EXISTS v_products_effective_price")
            connection.commit()
            print("✓ View cũ đã xóa")
        except:
            pass
        
        # Create new view with proper logic
        print("\nTạo view mới với logic chính xác...")
        new_view_sql = """
        CREATE VIEW v_products_effective_price AS
        SELECT 
            p.id,
            p.name,
            p.slug,
            p.short_desc,
            p.description,
            p.unit,
            p.image_url,
            p.price,
            p.sale_price,
            p.sale_start,
            p.sale_end,
            p.sale_active,
            p.is_active,
            p.created_at,
            p.updated_at,
            CASE 
                WHEN p.sale_price IS NOT NULL 
                    AND p.sale_active = 1
                    AND (p.sale_start IS NULL OR p.sale_start <= NOW())
                    AND (p.sale_end IS NULL OR p.sale_end >= NOW())
                THEN p.sale_price
                ELSE p.price
            END as effective_price
        FROM products p
        WHERE p.is_active = 1
        """
        
        cursor.execute(new_view_sql)
        connection.commit()
        print("✓ View mới đã tạo với logic đúng:")
        print("  - Kiểm tra sale_active = 1")
        print("  - Kiểm tra sale_start/sale_end dates")
        print("  - Chỉ dùng sale_price khi tất cả điều kiện đúng")
        
        # Test the new view
        print("\n" + "="*100)
        print("TEST VIEW MỚI")
        print("="*100)
        
        cursor.execute("""
            SELECT 
                id,
                name,
                price,
                sale_price,
                sale_active,
                effective_price
            FROM v_products_effective_price
            WHERE sale_price IS NOT NULL
            LIMIT 5
        """)
        
        results = cursor.fetchall()
        print(f"\n{'ID':<5} {'Name':<25} {'Price':<12} {'Sale':<12} {'Active':<8} {'Effective':<12}")
        print("-"*80)
        
        for row in results:
            name_short = (row[1][:23] + '..') if len(row[1]) > 25 else row[1]
            print(f"{row[0]:<5} {name_short:<25} {float(row[2]):<12.0f} {float(row[3]) if row[3] else 0:<12.0f} {row[4]:<8} {float(row[5]):<12.0f}")
        
        print("\n" + "="*100)
        print("✅ SỬA HOÀN TẤT!")
        print("="*100)
        print("\nView bây giờ:")
        print("  - Hỗ trợ cột 'sale_active'")
        print("  - Logic tính giá chính xác")
        print("  - Giá sẽ ổn định")
        
        cursor.close()
        connection.close()
        return True
        
    except Exception as e:
        print(f"❌ Lỗi: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    fix_view()
