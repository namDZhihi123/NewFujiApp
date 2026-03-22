# Hướng dẫn thêm tính năng Product Variants và Chi tiết sản phẩm

## Các tính năng đã thêm:

### 1. **Product Variants (Size/Loại sản phẩm)**
- Khách hàng có thể chọn size/loại sản phẩm khác nhau (Loại 1, Loại 2, Size S/M/L, v.v.)
- Mỗi variant có giá riêng
- Giá sẽ tự động cập nhật khi khách hàng chọn variant khác
- Hỗ trợ hiển thị giá theo đơn vị (kg, hộp, bộ, v.v.)

### 2. **Thông tin chi tiết sản phẩm**
- Mô tả chi tiết sản phẩm (description field)
- Thông tin nguồn gốc (xuất xứ, nhà cung cấp)
- Ngày nhập hàng (lấy từ stock movements)
- Đơn vị tính (kg cho trái cây bán theo cân, hộp cho nho, bộ cho giỏ quà)

### 3. **Giao diện cải thiện**
- Dropdown chọn size/loại
- Hiển thị giá theo variant được chọn
- Box thông tin nguồn gốc
- Phần mô tả chi tiết riêng biệt

## Cách chạy migration:

### Bước 1: Backup database
```bash
# Backup database hiện tại trước khi chạy migration
mysqldump -u root -p fuji_db > fuji_db_backup_$(date +%Y%m%d).sql
```

### Bước 2: Chạy migration script
```bash
# Đảm bảo bạn đang ở thư mục gốc của project
cd "C:\Users\Hi\Downloads\fuji_app bản 3\fuji_app"

# Chạy migration SQL
mysql -u root -p fuji_db < add_product_variants.sql
```

Hoặc import thông qua phpMyAdmin/MySQL Workbench:
1. Mở file `add_product_variants.sql`
2. Import vào database `fuji_db`

### Bước 3: Khởi động lại ứng dụng
```bash
# Nếu đang chạy app, dừng lại và khởi động lại
python manage.py
```

## Sử dụng tính năng:

### 1. Thêm variant cho sản phẩm (qua Admin):
Sau khi chạy migration, các sản phẩm táo và nho đã có sẵn variants mẫu. 

Để thêm variant mới cho sản phẩm khác:
```sql
INSERT INTO product_variants (product_id, variant_name, price, sale_price, price_per_unit, sort_order, is_default)
VALUES (
    [ID sản phẩm],
    'Loại 1 (Cao cấp)',
    150000,
    135000,
    150000,
    1,
    1
);
```

### 2. Cập nhật mô tả chi tiết sản phẩm:
```sql
UPDATE products 
SET description = 'Mô tả chi tiết về sản phẩm...',
    unit = 'kg'
WHERE id = [ID sản phẩm];
```

### 3. Các đơn vị tính phổ biến:
- `kg` - Trái cây bán theo cân (táo, cam, lê, v.v.)
- `hộp` - Trái cây đóng hộp (nho, cherry, v.v.)
- `bộ` - Giỏ quả, set quà tặng
- `trái` - Bán lẻ theo quả

## Ví dụ về Variants:

### Táo (bán theo loại):
- Loại 1 (Cao cấp) - 120,000 VNĐ/kg
- Loại 2 (Trung bình) - 99,000 VNĐ/kg

### Nho (bán theo hộp):
- Hộp 500g - 249,000 VNĐ
- Hộp 1kg - 473,000 VNĐ

### Cam (bán theo size):
- Size to (Loại 1) - 115,000 VNĐ/kg
- Size vừa (Loại 2) - 99,000 VNĐ/kg

## Lưu ý:
- Tất cả trái cây KHÔNG phải giỏ quà đều được set đơn vị mặc định là 'kg'
- Giỏ quà/SET được set đơn vị là 'bộ'
- Thông tin nguồn gốc và ngày nhập được lấy từ lần nhập hàng mới nhất
- Nếu sản phẩm không có variants, giá mặc định của sản phẩm sẽ được sử dụng

## Troubleshooting:

### Lỗi khi chạy migration:
```bash
# Kiểm tra connection database
mysql -u root -p

# Kiểm tra database tồn tại
SHOW DATABASES;

# Chọn database
USE fuji_db;

# Kiểm tra các bảng
SHOW TABLES;
```

### Không thấy variants hiển thị:
- Kiểm tra `is_active = 1` trong bảng product_variants
- Đảm bảo `product_id` đúng
- Xóa cache nếu có

### Lỗi giá không cập nhật khi chọn variant:
- Kiểm tra Console trong trình duyệt (F12)
- Đảm bảo JavaScript đã load đúng
- Clear browser cache
