"""
Script to diagnose and fix product price issues
"""
import pymysql
import sys

def check_and_fix_prices():
    """Check product prices and fix any issues"""
    try:
        print("="*60)
        print("KIỂM TRA VÀ SỬA LỖI GIÁ SẢN PHẨM")
        print("="*60)
        
        print("\nĐang kết nối database...")
        connection = pymysql.connect(
            host='localhost',
            user='root',
            password='',
            database='fuji',
            charset='utf8mb4'
        )
        
        print("✓ Kết nối thành công!")
        cursor = connection.cursor()
        
        # 1. Check if ProductEffectivePrice view exists
        print("\n[1/4] Kiểm tra view v_products_effective_price...")
        cursor.execute("SHOW TABLES LIKE 'v_products_effective_price'")
        view_exists = cursor.fetchone()
        
        if view_exists:
            print("✓ View tồn tại")
            # Check view content
            cursor.execute("""
                SELECT COUNT(*) FROM v_products_effective_price
            """)
            count = cursor.fetchone()[0]
            print(f"✓ View có {count} sản phẩm")
        else:
            print("✗ View không tồn tại! Tạo view...")
            create_view_sql = """
            CREATE OR REPLACE VIEW v_products_effective_price AS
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
            cursor.execute(create_view_sql)
            connection.commit()
            print("✓ View đã được tạo")
        
        # 2. Check if there are products with invalid prices
        print("\n[2/4] Kiểm tra sản phẩm có giá không hợp lệ...")
        cursor.execute("""
            SELECT id, name, price, sale_price 
            FROM products 
            WHERE price IS NULL OR price <= 0
        """)
        invalid = cursor.fetchall()
        if invalid:
            print(f"✗ Tìm thấy {len(invalid)} sản phẩm có giá không hợp lệ:")
            for row in invalid:
                print(f"  - {row[1]} (ID: {row[0]}, price: {row[2]}, sale_price: {row[3]})")
        else:
            print("✓ Tất cả sản phẩm đều có giá hợp lệ")
        
        # 3. Check if sale dates are correct
        print("\n[3/4] Kiểm tra ngày sale...")
        cursor.execute("""
            SELECT id, name, sale_start, sale_end, sale_active
            FROM products 
            WHERE sale_price IS NOT NULL 
            AND sale_active = 1
        """)
        sales = cursor.fetchall()
        print(f"✓ Tìm thấy {len(sales)} sản phẩm đang sale")
        
        # 4. Reset sale_active flag if dates are invalid
        print("\n[4/4] Sửa flag sale_active nếu ngày không hợp lệ...")
        cursor.execute("""
            UPDATE products 
            SET sale_active = 0 
            WHERE sale_start IS NOT NULL AND sale_start > NOW()
        """)
        fixed1 = cursor.rowcount
        
        cursor.execute("""
            UPDATE products 
            SET sale_active = 0 
            WHERE sale_end IS NOT NULL AND sale_end < NOW()
        """)
        fixed2 = cursor.rowcount
        
        if fixed1 + fixed2 > 0:
            print(f"✓ Đã sửa {fixed1 + fixed2} sản phẩm")
            connection.commit()
        else:
            print("✓ Không cần sửa")
        
        # 5. Show sample prices
        print("\n" + "="*60)
        print("MẪU GIÁ SẢN PHẨM")
        print("="*60)
        cursor.execute("""
            SELECT 
                id,
                name,
                price,
                sale_price,
                sale_active,
                sale_start,
                sale_end,
                CASE 
                    WHEN sale_price IS NOT NULL 
                        AND sale_active = 1
                        AND (sale_start IS NULL OR sale_start <= NOW())
                        AND (sale_end IS NULL OR sale_end >= NOW())
                    THEN sale_price
                    ELSE price
                END as effective_price
            FROM products 
            WHERE is_active = 1
            LIMIT 5
        """)
        samples = cursor.fetchall()
        print(f"\n{'ID':<5} {'Tên sản phẩm':<30} {'Giá':<12} {'Sale':<12} {'Hiệu lực':<12}")
        print("-"*75)
        for row in samples:
            name = (row[1][:28] + '..') if len(row[1]) > 30 else row[1]
            print(f"{row[0]:<5} {name:<30} {float(row[2]):<12.0f} {str(row[3]):<12} {float(row[7]):<12.0f}")
        
        print("\n" + "="*60)
        print("✅ KIỂM TRA HOÀN TẤT!")
        print("="*60)
        print("\nGiá sản phẩm bây giờ sẽ ổn định.")
        print("Hãy refresh trang trong trình duyệt (Ctrl+F5)")
        
        cursor.close()
        connection.close()
        return True
        
    except pymysql.Error as e:
        print(f"\n❌ Lỗi database: {str(e)}")
        return False
    except Exception as e:
        print(f"\n❌ Lỗi: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    success = check_and_fix_prices()
    sys.exit(0 if success else 1)
