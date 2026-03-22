# Cấu trúc website (FujiShop)

Tài liệu này tóm tắt cấu trúc dự án và nơi các phần của website nằm ở đâu (backend Flask, API, templates, static, services…).

## 1) Điểm khởi chạy (entrypoints)

- `manage.py`
  - Tạo app bằng `create_app()`.
  - Có các lệnh Flask CLI: `init_db`, `seed_db`, `reset_db`.
- `wsgi.py`
  - Dùng cho WSGI server (gunicorn/uwsgi/hosting), cũng gọi `create_app()`.

## 2) App factory và nơi đăng ký routes

- `app/__init__.py`
  - Hàm `create_app(config_name=None)` là “trung tâm” của toàn bộ website.
  - Các việc chính:
    - Load config từ `config.py`.
    - Init extensions (`SQLAlchemy`, `JWT`, `Limiter`, `CSRF`…)
    - Init database custom (`app/db.py`) + chạy các “runtime migrations” trong `app/utils/db_migrations.py`.
    - Đăng ký Jinja filters (`vnd`, avatar*).
    - Đăng ký blueprints:
      - API: `app.api.api_bp` (prefix `/api/v1`)
      - Frontend site: `site_bp` (không prefix)
      - Admin: `admin_bp` (prefix `/admin`)
      - Chat bot UI: `chat_bot_bp` (prefix `/chat`)
    - Error handlers: 404/500 + error handlers cho API.
    - Healthcheck: `/health`

## 3) Extensions (Flask extensions)

- `app/extensions.py`
  - `db`: Flask-SQLAlchemy
  - `migrate`: Flask-Migrate
  - `jwt`: Flask-JWT-Extended
  - `limiter`: Flask-Limiter
  - `ma`: Flask-Marshmallow
  - `csrf`: CSRFProtect phiên bản custom (tự bỏ qua các request bắt đầu bằng `/api/`)

## 4) Database layer

Dự án đang dùng **2 kiểu truy cập DB** song song:

1) Flask-SQLAlchemy (`app/extensions.py` -> `db`)
- Các model ORM nằm trong `app/models/`.

2) SQLAlchemy “automap” (`app/db.py`)
- `init_db(app)` tạo engine/session và reflect schema.
- Các blueprint site/admin thường lấy session qua `get_session()` / `get_db_session()`.

## 5) Blueprints & routes chính

### 5.1 Frontend (web pages)

- `app/blueprints/site/views.py` (Blueprint `site_bp`, không url_prefix)
  - Chứa các trang chính của khách hàng: home, category list, product detail, cart, checkout, login/register, profile, orders, review…
  - Render templates trong `app/templates/site/`.

- `app/blueprints/admin/__init__.py` + `app/blueprints/admin/views.py`
  - Blueprint `admin_bp` (prefix `/admin`).
  - Các trang quản trị: dashboard, quản lý sản phẩm, đơn hàng, thống kê sale…
  - Render templates trong `app/templates/admin/`.

- `app/blueprints/chat_bot/__init__.py` + `app/blueprints/chat_bot/views.py`
  - Blueprint `chat_bot_bp` (prefix `/chat`).
  - Trang UI chatbot: `GET /chat/` -> `app/templates/chat_bot/chat.html`
  - Endpoint UI gọi API nội bộ: `POST /chat/api/message` (proxy sang `/api/v1/chat/message`).

### 5.2 API (JSON)

- `app/api/__init__.py`
  - Tạo `api_bp` với prefix `/api/v1`.
  - Register sub-blueprints:
    - `chat_bp` (prefix `/chat`)
    - `backend_bp` (prefix `/backend`)

- `app/api/public.py`
  - Public endpoints (không yêu cầu auth):
    - `GET /api/v1/categories`
    - `GET /api/v1/products`
    - `GET /api/v1/products/<slug>`
    - `GET/POST /api/v1/products/<slug>/reviews`
  - Orders (có login): `POST /api/v1/orders`, `GET /api/v1/orders/<order_code>`, …

- `app/api/chat.py`
  - `chat_bp` (prefix `/api/v1/chat/...` sau khi mount vào `api_bp`).
  - Chatbot tích hợp AWS Bedrock Claude 3 Haiku (hoặc trả lỗi nếu chưa cấu hình AWS).
  - Có lưu lịch sử chat (model `ChatHistory`).

- `app/api/backend.py`
  - `backend_bp` (prefix `/api/v1/backend/...`).
  - Dispatcher cho chatbot: search sản phẩm, lọc theo category/giá/sale, trả dữ liệu để chatbot dựng câu trả lời.

## 6) Templates (HTML)

Thư mục: `app/templates/`

- `base.html`: layout tổng.
- `_partials/`: các mảnh dùng chung (navbar, footer, pagination, product_card, rating_stars, chatbot widget…).
- `site/`: giao diện khách hàng (home, products, product_detail, cart, checkout, login, profile, orders…).
- `admin/`: giao diện quản trị.
- `chat_bot/`: giao diện chat bot.
- `404.html`: trang 404.

## 7) Static assets (CSS/JS)

Thư mục: `app/static/`

- `css/custom.css`: style.
- `js/auth.js`, `js/checkout.js`: logic JS cho auth/checkout.

## 8) Business layer (Service/Repository/Schema)

- `app/services/`: nghiệp vụ (đặt hàng, momo, pricing/sale, loyalty, stock, review…)
- `app/repositories/`: truy xuất dữ liệu (Category/Product/Order/Review/Stock…)
- `app/schemas/`: schema (Marshmallow) cho API request/response.
- `app/utils/`: tiện ích (pagination, slugs, idempotency, migrations runtime, avatar utils…)

## 9) Gợi ý cách “đi từ URL ra file”

- Trang web (HTML):
  - URL thường map vào `app/blueprints/site/views.py` hoặc `app/blueprints/admin/views.py` hoặc `app/blueprints/chat_bot/views.py`.
  - Sau đó `render_template('...')` sẽ trỏ tới file trong `app/templates/...`.

- API (JSON):
  - URL bắt đầu bằng `/api/v1/...` nằm trong `app/api/*.py`.

---

Nếu bạn muốn, mình có thể tạo thêm một file `ROUTES_MAP.md` liệt kê đầy đủ các route quan trọng (kèm prefix) theo từng blueprint.
