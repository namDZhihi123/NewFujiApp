"""Add order_id column to product_reviews table"""

import pymysql
from config import Config
from sqlalchemy.engine.url import make_url

def add_order_id_column():
    """Add order_id column to product_reviews table"""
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
                # Check if column already exists
                cursor.execute("""
                    SELECT COUNT(*) as count
                    FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = %s
                      AND TABLE_NAME = 'product_reviews'
                      AND COLUMN_NAME = 'order_id'
                """, (db_url.database,))
                
                result = cursor.fetchone()
                
                if result['count'] == 0:
                    print("Thêm cột order_id vào bảng product_reviews...")
                    cursor.execute("""
                        ALTER TABLE product_reviews
                        ADD COLUMN order_id BIGINT NULL AFTER product_id,
                        ADD CONSTRAINT fk_review_order
                        FOREIGN KEY (order_id) REFERENCES orders(id)
                        ON DELETE SET NULL
                    """)
                    connection.commit()
                    print("✅ Đã thêm cột order_id thành công!")
                else:
                    print("✅ Cột order_id đã tồn tại!")
                
                # Check current schema
                cursor.execute("""
                    SELECT COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_KEY
                    FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = %s
                      AND TABLE_NAME = 'product_reviews'
                    ORDER BY ORDINAL_POSITION
                """, (db_url.database,))
                
                columns = cursor.fetchall()
                print("\nCấu trúc bảng product_reviews hiện tại:")
                print("-" * 80)
                for col in columns:
                    print(f"  {col['COLUMN_NAME']:20} {col['COLUMN_TYPE']:20} "
                          f"NULL: {col['IS_NULLABLE']:3} KEY: {col['COLUMN_KEY']}")
                
    except Exception as e:
        print(f"❌ Lỗi: {e}")
        raise

if __name__ == '__main__':
    add_order_id_column()
