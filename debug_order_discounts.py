import pymysql
from config import Config
from sqlalchemy.engine.url import make_url

u = make_url(Config.SQLALCHEMY_DATABASE_URI)
conn = pymysql.connect(
    host=u.host or 'localhost',
    user=u.username or 'root',
    password=u.password or '',
    database=u.database,
    charset='utf8mb4',
    cursorclass=pymysql.cursors.DictCursor
)

with conn:
    with conn.cursor() as c:
        c.execute(
            """
            SELECT order_code, subtotal, discount_code, discount_amount, grand_total, payment_method, created_at
            FROM orders
            ORDER BY id DESC
            LIMIT 30
            """
        )
        rows = c.fetchall()
        print('--- Recent Orders ---')
        for r in rows:
            print(r)

        c.execute(
            """
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN discount_code IS NOT NULL AND discount_code <> '' THEN 1 ELSE 0 END) AS with_code,
                   SUM(CASE WHEN discount_amount > 0 THEN 1 ELSE 0 END) AS with_discount
            FROM orders
            """
        )
        print('--- Summary ---')
        print(c.fetchone())
