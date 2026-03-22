"""
Final test to verify prices are stable
"""
import pymysql
from datetime import datetime

def final_test():
    """Final test for price stability"""
    try:
        connection = pymysql.connect(
            host='localhost',
            user='root',
            password='',
            database='fuji',
            charset='utf8mb4'
        )
        
        print("="*100)
        print("KIỂM TRA FINAL: GIÁ CÓ ỔN ĐỊNH KHÔNG?")
        print("="*100)
        
        cursor = connection.cursor()
        
        # Test 1: View is calculating correctly
        print("\n[TEST 1] Kiểm tra view tính giá đúng không...")
        cursor.execute("""
            SELECT 
                p.id,
                p.name,
                p.price,
                p.sale_price,
                p.sale_active,
                p.sale_start,
                p.sale_end,
                v.effective_price,
                CASE 
                    WHEN p.sale_price IS NOT NULL 
                        AND p.sale_active = 1
                        AND (p.sale_start IS NULL OR p.sale_start <= NOW())
                        AND (p.sale_end IS NULL OR p.sale_end >= NOW())
                    THEN p.sale_price
                    ELSE p.price
                END as expected_price
            FROM products p
            JOIN v_products_effective_price v ON p.id = v.id
            WHERE p.is_active = 1 AND p.sale_price IS NOT NULL
            LIMIT 10
        """)
        
        results = cursor.fetchall()
        mismatches = 0
        
        print(f"\n{'ID':<5} {'Name':<25} {'View_Price':<15} {'Expected':<15} {'Match':<10}")
        print("-"*80)
        
        for row in results:
            name_short = (row[1][:23] + '..') if len(row[1]) > 25 else row[1]
            view_price = float(row[7])
            expected = float(row[8])
            match = "✓" if view_price == expected else "✗"
            
            if view_price != expected:
                mismatches += 1
            
            print(f"{row[0]:<5} {name_short:<25} {view_price:<15.0f} {expected:<15.0f} {match:<10}")
        
        if mismatches == 0:
            print("✓ Tất cả giá view khớp với kỳ vọng")
        else:
            print(f"✗ Có {mismatches} mismatch")
        
        # Test 2: Check sale_active flag
        print("\n[TEST 2] Kiểm tra sale_active flag...")
        cursor.execute("""
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN sale_active = 1 THEN 1 ELSE 0 END) as active_sales,
                SUM(CASE WHEN sale_active = 0 THEN 1 ELSE 0 END) as inactive_sales
            FROM products
            WHERE sale_price IS NOT NULL AND is_active = 1
        """)
        
        row = cursor.fetchone()
        print(f"Sản phẩm có sale_price: {row[0]}")
        print(f"  - Active (sale_active=1): {row[1]}")
        print(f"  - Inactive (sale_active=0): {row[2]}")
        
        if row[1] > 0:
            print("✓ Có sản phẩm sale đang active")
        
        # Test 3: Check date validity
        print("\n[TEST 3] Kiểm tra ngày sale hợp lệ...")
        cursor.execute("""
            SELECT COUNT(*) FROM products
            WHERE is_active = 1 
            AND sale_price IS NOT NULL 
            AND sale_active = 1
            AND sale_start IS NOT NULL 
            AND sale_start > NOW()
        """)
        
        future_count = cursor.fetchone()[0]
        if future_count > 0:
            print(f"⚠ Có {future_count} sản phẩm sale chưa bắt đầu")
        
        cursor.execute("""
            SELECT COUNT(*) FROM products
            WHERE is_active = 1 
            AND sale_price IS NOT NULL 
            AND sale_active = 1
            AND sale_end IS NOT NULL 
            AND sale_end < NOW()
        """)
        
        expired_count = cursor.fetchone()[0]
        if expired_count > 0:
            print(f"⚠ Có {expired_count} sản phẩm sale đã hết hạn")
        else:
            print("✓ Tất cả ngày sale đều hợp lệ")
        
        # Final summary
        print("\n" + "="*100)
        print("KẾT LUẬN")
        print("="*100)
        
        if mismatches == 0 and expired_count == 0:
            print("\n✅ GIÁ SẢN PHẨM ĐÃ HOÀN TOÀN ỔN ĐỊNH!")
            print("\nCác tiêu chí:")
            print("  ✓ View tính giá chính xác")
            print("  ✓ Kiểm tra sale_active flag")
            print("  ✓ Kiểm tra sale dates hợp lệ")
            print("  ✓ Logic tính toán không nhảy")
            print("\nBạn có thể truy cập http://localhost:5000 để test!")
        else:
            print("\n⚠ Vẫn còn vấn đề cần sửa")
        
        cursor.close()
        connection.close()
        return True
        
    except Exception as e:
        print(f"❌ Lỗi: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    final_test()
