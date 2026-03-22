-- Migration script to add product variants and additional fields

-- Add description and unit fields to products table
ALTER TABLE `products` 
ADD COLUMN `description` TEXT NULL AFTER `short_desc`,
ADD COLUMN `unit` VARCHAR(50) DEFAULT 'kg' AFTER `description`;

-- Create product_variants table for different sizes/types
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

-- Sample data: Add variants for some fruit products
-- Táo (all types of apples can have size variants)
INSERT INTO `product_variants` (`product_id`, `variant_name`, `price`, `sale_price`, `price_per_unit`, `sort_order`, `is_default`) 
SELECT id, 'Loại 1 (Cao cấp)', price * 1.2, sale_price * 1.2, price * 1.2, 1, 1
FROM products WHERE name LIKE '%Táo%' AND id IN (7, 13, 14);

INSERT INTO `product_variants` (`product_id`, `variant_name`, `price`, `sale_price`, `price_per_unit`, `sort_order`, `is_default`) 
SELECT id, 'Loại 2 (Trung bình)', price, sale_price, price, 2, 0
FROM products WHERE name LIKE '%Táo%' AND id IN (7, 13, 14);

-- Cam (oranges)
INSERT INTO `product_variants` (`product_id`, `variant_name`, `price`, `sale_price`, `price_per_unit`, `sort_order`, `is_default`) 
SELECT id, 'Loại 1 (Size to)', price * 1.15, sale_price * 1.15, price * 1.15, 1, 1
FROM products WHERE name LIKE '%Cam%';

INSERT INTO `product_variants` (`product_id`, `variant_name`, `price`, `sale_price`, `price_per_unit`, `sort_order`, `is_default`) 
SELECT id, 'Loại 2 (Size vừa)', price, sale_price, price, 2, 0
FROM products WHERE name LIKE '%Cam%';

-- Nho variants (grapes by box size)
INSERT INTO `product_variants` (`product_id`, `variant_name`, `price`, `sale_price`, `price_per_unit`, `sort_order`, `is_default`) 
SELECT id, 'Hộp 500g', price, sale_price, price / 0.5, 1, 1
FROM products WHERE name LIKE '%Nho%';

INSERT INTO `product_variants` (`product_id`, `variant_name`, `price`, `sale_price`, `price_per_unit`, `sort_order`, `is_default`) 
SELECT id, 'Hộp 1kg', price * 1.9, sale_price * 1.9, price * 1.9, 2, 0
FROM products WHERE name LIKE '%Nho%';

-- Update unit for products
UPDATE products SET unit = 'kg' WHERE name NOT LIKE '%SET%' AND name NOT LIKE '%Giỏ%' AND name NOT LIKE '%Hộp%';
UPDATE products SET unit = 'bộ' WHERE name LIKE '%SET%' OR name LIKE '%Giỏ%';
UPDATE products SET unit = 'hộp' WHERE name LIKE '%Hộp%';

-- Add sample descriptions for some products
UPDATE products SET description = 'Táo Fuji Nam Phi với vị ngọt tự nhiên, giòn và mọng nước. Giàu vitamin C và chất xơ, tốt cho sức khỏe. Được nhập khẩu trực tiếp từ các vườn táo nổi tiếng ở Nam Phi. Sản phẩm được bảo quản trong điều kiện lạnh tối ưu để giữ độ tươi ngon.' WHERE id = 7;

UPDATE products SET description = 'Nho xanh sữa Hàn Quốc nổi tiếng với vị ngọt thanh, múi to và không hạt. Quả mọng nước, thơm ngon đặc trưng. Được trồng theo công nghệ hiện đại tại Hàn Quốc, đảm bảo an toàn vệ sinh thực phẩm.' WHERE id = 8;

UPDATE products SET description = 'Cherry Canada tươi ngon, màu đỏ tươi, vị ngọt đậm đà và thơm ngon. Được nhập khẩu trực tiếp từ các vườn cherry uy tín tại Canada. Cherry giàu chất chống oxi hóa, tốt cho sức khỏe tim mạch và làm đẹp da.' WHERE id = 12;

UPDATE products SET description = 'Lê quả tươi mọng nước, ngọt thanh mát. Thịt quả giòn, mềm và thơm. Giàu vitamin và khoáng chất, tốt cho hệ tiêu hóa. Sản phẩm được chọn lọc kỹ càng, đảm bảo chất lượng cao nhất.' WHERE id = 1;
