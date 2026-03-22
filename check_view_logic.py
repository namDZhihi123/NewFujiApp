"""
Check the view logic for effective price calculation
"""
import pymysql

def check_view_logic():
    """Check if view is calculating prices correctly"""
    try:
        connection = pymysql.connect(
            host='localhost',
            user='root',
            password='',
            database='fuji',
            charset='utf8mb4'
        )
        
        print("="*100)
        print("KIỂM TRA LOGIC TÍNH GIÁ - VIEW v_products_effective_price")
        print("="*100)
        
        cursor = connection.cursor()
        
        # Check view definition
        cursor.execute("""
            SELECT VIEW_DEFINITION FROM INFORMATION_SCHEMA.VIEWS 
            WHERE TABLE_SCHEMA = 'fuji' AND TABLE_NAME = 'v_products_effective_price'
        """)
        view_def = cursor.fetchone()
        
        if view_def:
            print("\nCurrent View Definition:")
            print(view_def[0])
        else:
            print("\n✗ View does not exist!")
            return False
        
        # Test the view with sample data
        print("\n" + "="*100)
        print("TEST VIEW DENGAN DỮ LIỆU THỰC TẾ")
        print("="*100)
        
        cursor.execute("""
            SELECT 
                id,
                name,
                price,
                sale_price,
                sale_active,
                sale_start,
                sale_end,
                effective_price
            FROM v_products_effective_price
            LIMIT 5
        """)
        
        results = cursor.fetchall()
        
        print(f"\n{'ID':<5} {'Name':<25} {'Price':<12} {'Sale':<12} {'Active':<8} {'Effective':<12}")
        print("-"*80)
        
        for row in results:
            name_short = (row[1][:23] + '..') if len(row[1]) > 25 else row[1]
            print(f"{row[0]:<5} {name_short:<25} {float(row[2]):<12.0f} {str(row[3]):<12} {row[4]:<8} {float(row[7]):<12.0f}")
        
        # Check if there's mismatch
        print("\n" + "="*100)
        print("KIỂM TRA SỰ KHÔNG PHù HỢP GIỮA LOGIC TÍNH VÀ DỮ LIỆU")
        print("="*100)
        
        cursor.execute("""
            SELECT 
                id, name, price, sale_price, sale_active, effective_price,
                CASE 
                    WHEN sale_price IS NOT NULL 
                        AND sale_active = 1
                        AND (sale_start IS NULL OR sale_start <= NOW())
                        AND (sale_end IS NULL OR sale_end >= NOW())
                    THEN sale_price
                    ELSE price
                END as expected_price
            FROM v_products_effective_price
            WHERE effective_price != CASE 
                WHEN sale_price IS NOT NULL 
                    AND sale_active = 1
                    AND (sale_start IS NULL OR sale_start <= NOW())
                    AND (sale_end IS NULL OR sale_end >= NOW())
                THEN sale_price
                ELSE price
            END
            LIMIT 10
        """)
        
        mismatches = cursor.fetchall()
        
        if mismatches:
            print(f"\n✗ Tìm thấy {len(mismatches)} sản phẩm có giá không khớp:")
            print(f"\n{'ID':<5} {'Name':<25} {'Actual':<12} {'Expected':<12} {'Difference':<12}")
            print("-"*80)
            for row in mismatches:
                name_short = (row[1][:23] + '..') if len(row[1]) > 25 else row[1]
                diff = float(row[5]) - float(row[7])
                print(f"{row[0]:<5} {name_short:<25} {float(row[5]):<12.0f} {float(row[7]):<12.0f} {diff:<12.0f}")
        else:
            print("\n✓ Tất cả giá đều khớp với logic tính toán")
        
        cursor.close()
        connection.close()
        return len(mismatches) == 0
        
    except Exception as e:
        print(f"❌ Lỗi: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == '__main__':
    check_view_logic()
