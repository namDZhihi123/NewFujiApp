"""
Simple migration script to add missing columns to products table
"""
import pymysql
import sys

def run_simple_migration():
    """Run simple migration to add missing columns"""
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
        
        # Check if columns already exist
        print("\nKiểm tra các cột...")
        
        try:
            cursor.execute("SHOW COLUMNS FROM products LIKE 'description'")
            if cursor.fetchone():
                print("✓ Cột 'description' đã tồn tại")
            else:
                raise Exception("description column not found")
        except:
            print("  Thêm cột 'description'...")
            cursor.execute("ALTER TABLE products ADD COLUMN description TEXT NULL AFTER short_desc")
            connection.commit()
            print("  ✓ Cột 'description' đã được thêm")
        
        try:
            cursor.execute("SHOW COLUMNS FROM products LIKE 'unit'")
            if cursor.fetchone():
                print("✓ Cột 'unit' đã tồn tại")
            else:
                raise Exception("unit column not found")
        except:
            print("  Thêm cột 'unit'...")
            cursor.execute("ALTER TABLE products ADD COLUMN unit VARCHAR(50) DEFAULT 'kg' AFTER description")
            connection.commit()
            print("  ✓ Cột 'unit' đã được thêm")
        
        print("\n" + "="*60)
        print("✅ HOÀN TẤT!")
        print("="*60)
        print("\nCác cột đã được thêm vào bảng products:")
        print("  - description (TEXT)")
        print("  - unit (VARCHAR(50), mặc định: 'kg')")
        print("\nBạn có thể khởi động lại ứng dụng ngay bây giờ!")
        
        cursor.close()
        connection.close()
        return True
        
    except FileNotFoundError as e:
        print(f"\n❌ Lỗi: {str(e)}")
        return False
    except pymysql.Error as e:
        print(f"\n❌ Lỗi database: {str(e)}")
        print("\nKiểm tra:")
        print("  1. MySQL/XAMPP đã khởi động chưa?")
        print("  2. Database 'fuji' đã tồn tại chưa?")
        print("  3. User 'root' có mật khẩu không?")
        return False
    except Exception as e:
        print(f"\n❌ Lỗi: {str(e)}")
        return False

if __name__ == '__main__':
    print("="*60)
    print("MIGRATION: Thêm các cột bị thiếu vào bảng products")
    print("="*60)
    
    success = run_simple_migration()
    sys.exit(0 if success else 1)
