"""
Script to run product variants migration
"""
import pymysql
import sys

def run_migration():
    """Run the migration SQL script"""
    try:
        # Connect to database
        print("Đang kết nối database...")
        connection = pymysql.connect(
            host='localhost',
            user='root',
            password='',
            database='fuji',
            charset='utf8mb4'
        )
        
        print("Kết nối thành công!")
        cursor = connection.cursor()
        
        # Read SQL file
        print("\nĐọc file migration...")
        with open('add_product_variants.sql', 'r', encoding='utf-8') as f:
            sql_script = f.read()
        
        # Split into individual statements
        statements = [s.strip() for s in sql_script.split(';') if s.strip()]
        
        print(f"\nTìm thấy {len(statements)} câu lệnh SQL")
        
        # Execute each statement
        for i, statement in enumerate(statements, 1):
            if statement:
                try:
                    print(f"\n[{i}/{len(statements)}] Đang thực thi...")
                    # Show first 100 chars of statement
                    preview = statement[:100].replace('\n', ' ')
                    print(f"  {preview}...")
                    
                    cursor.execute(statement)
                    connection.commit()
                    print(f"  ✓ Thành công")
                except Exception as e:
                    print(f"  ✗ Lỗi: {str(e)}")
                    # Continue with other statements even if one fails
                    connection.rollback()
        
        print("\n" + "="*60)
        print("HOÀN TẤT MIGRATION!")
        print("="*60)
        print("\nKiểm tra kết quả:")
        
        # Check if table was created
        cursor.execute("SHOW TABLES LIKE 'product_variants'")
        result = cursor.fetchone()
        if result:
            print("✓ Bảng product_variants đã được tạo")
            
            # Count variants
            cursor.execute("SELECT COUNT(*) FROM product_variants")
            count = cursor.fetchone()[0]
            print(f"✓ Đã thêm {count} variants mẫu")
        
        # Check if columns were added to products table
        cursor.execute("SHOW COLUMNS FROM products LIKE 'description'")
        if cursor.fetchone():
            print("✓ Trường 'description' đã được thêm vào bảng products")
        
        cursor.execute("SHOW COLUMNS FROM products LIKE 'unit'")
        if cursor.fetchone():
            print("✓ Trường 'unit' đã được thêm vào bảng products")
        
        # Count products with descriptions
        cursor.execute("SELECT COUNT(*) FROM products WHERE description IS NOT NULL")
        desc_count = cursor.fetchone()[0]
        print(f"✓ Đã thêm mô tả cho {desc_count} sản phẩm")
        
        print("\n✅ Migration hoàn tất! Bạn có thể khởi động lại ứng dụng.")
        
        cursor.close()
        connection.close()
        
        return True
        
    except FileNotFoundError:
        print("\n❌ Lỗi: Không tìm thấy file 'add_product_variants.sql'")
        print("Đảm bảo bạn đang chạy script từ thư mục chứa file SQL")
        return False
        
    except pymysql.Error as e:
        print(f"\n❌ Lỗi database: {str(e)}")
        print("\nKiểm tra:")
        print("1. XAMPP/MySQL đã được khởi động chưa?")
        print("2. Database 'fuji' đã tồn tại chưa?")
        print("3. User 'root' có quyền truy cập không?")
        return False
        
    except Exception as e:
        print(f"\n❌ Lỗi không xác định: {str(e)}")
        return False

if __name__ == '__main__':
    print("="*60)
    print("MIGRATION: Thêm Product Variants và Chi tiết sản phẩm")
    print("="*60)
    
    confirm = input("\n⚠️  Bạn đã backup database chưa? (y/n): ")
    if confirm.lower() != 'y':
        print("\n⚠️  Vui lòng backup database trước khi chạy migration!")
        print("Chạy lệnh: mysqldump -u root fuji > fuji_backup.sql")
        sys.exit(0)
    
    success = run_migration()
    
    if success:
        print("\n📝 Xem file PRODUCT_VARIANTS_GUIDE.md để biết cách sử dụng")
        sys.exit(0)
    else:
        sys.exit(1)
