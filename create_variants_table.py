"""
Create product_variants table if it doesn't exist
"""
import pymysql
import sys

def create_variants_table():
    """Create product_variants table"""
    try:
        print("Đang kết nối database...")
        connection = pymysql.connect(
            host='localhost',
            user='root',
            password='',
            database='fuji',
            charset='utf8mb4'
        )
        
        print("✓ Kết nối thành công!")
        cursor = connection.cursor()
        
        # Check if product_variants table exists
        cursor.execute("SHOW TABLES LIKE 'product_variants'")
        if cursor.fetchone():
            print("\n✓ Bảng 'product_variants' đã tồn tại")
            print("✅ Không cần làm gì thêm!")
            cursor.close()
            connection.close()
            return True
        
        print("\n  Tạo bảng 'product_variants'...")
        
        # Create the table
        create_table_sql = """
        CREATE TABLE `product_variants` (
          `id` bigint(20) NOT NULL AUTO_INCREMENT,
          `product_id` bigint(20) NOT NULL,
          `variant_name` varchar(100) NOT NULL COMMENT 'Tên phân loại (Loại 1, Loại 2, Size S, M, L, etc.)',
          `price` decimal(12,2) NOT NULL COMMENT 'Giá của variant này',
          `sale_price` decimal(12,2) DEFAULT NULL,
          `price_per_unit` decimal(12,2) DEFAULT NULL COMMENT 'Giá trên mỗi đơn vị (VD: giá/kg)',
          `sort_order` int(11) DEFAULT 0 COMMENT 'Thứ tự hiển thị',
          `is_default` tinyint(1) DEFAULT 0 COMMENT 'Variant mặc định',
          `is_active` tinyint(1) DEFAULT 1,
          `created_at` datetime DEFAULT current_timestamp(),
          `updated_at` datetime DEFAULT current_timestamp() ON UPDATE current_timestamp(),
          PRIMARY KEY (`id`),
          KEY `idx_product_id` (`product_id`),
          KEY `idx_is_active` (`is_active`),
          CONSTRAINT `fk_variant_product` FOREIGN KEY (`product_id`) REFERENCES `products` (`id`) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
        """
        
        cursor.execute(create_table_sql)
        connection.commit()
        print("  ✓ Bảng 'product_variants' đã được tạo")
        
        print("\n" + "="*60)
        print("✅ HOÀN TẤT!")
        print("="*60)
        print("\nBảng product_variants đã được tạo thành công!")
        print("Các cột:")
        print("  - id (bigint, primary key)")
        print("  - product_id (foreign key -> products)")
        print("  - variant_name (varchar(100))")
        print("  - price (decimal(12,2))")
        print("  - sale_price (decimal(12,2), optional)")
        print("  - price_per_unit (decimal(12,2), optional)")
        print("  - sort_order (int, mặc định: 0)")
        print("  - is_default (tinyint, mặc định: 0)")
        print("  - is_active (tinyint, mặc định: 1)")
        print("\nBạn có thể khởi động lại ứng dụng ngay bây giờ!")
        
        cursor.close()
        connection.close()
        return True
        
    except pymysql.Error as e:
        print(f"\n❌ Lỗi database: {str(e)}")
        return False
    except Exception as e:
        print(f"\n❌ Lỗi: {str(e)}")
        return False

if __name__ == '__main__':
    print("="*60)
    print("CREATE TABLE: product_variants")
    print("="*60)
    
    success = create_variants_table()
    sys.exit(0 if success else 1)
