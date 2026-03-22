"""Flask CLI command to add product descriptions"""
from flask import current_app
from app.extensions import db
from app.models import Product


def normalize_name(name: str) -> str:
    return (name or "").strip().lower()


def build_generic_description(product_name: str) -> str:
    return (
        f"{product_name} là trái cây tươi được tuyển chọn kỹ lưỡng, giữ trọn độ tươi ngon và hương vị tự nhiên. "
        "Sản phẩm phù hợp dùng trực tiếp, làm salad, nước ép hoặc ăn nhẹ mỗi ngày. "
        "Fuji Fruit cam kết kiểm soát chất lượng và bảo quản đúng tiêu chuẩn trước khi giao đến khách hàng."
    )


CUSTOM_DESCRIPTIONS = {
    "kiwi vàng pháp": (
        "Kiwi vàng Pháp có ruột vàng óng, vị ngọt thanh dịu nhẹ và hương thơm tự nhiên. "
        "Thịt quả mềm mịn, ít chua, giàu vitamin C và chất xơ, phù hợp cho cả trẻ nhỏ lẫn người lớn. "
        "Sản phẩm được chọn lọc kỹ, bảo quản mát để giữ độ tươi và chất lượng khi đến tay khách hàng."
    ),
    "kiwi vàng newzealand": (
        "Kiwi vàng Newzealand nổi bật với vị ngọt đậm, mọng nước và màu ruột vàng đẹp mắt. "
        "Quả giàu vitamin C, kali và chất chống oxy hóa, thích hợp cho chế độ ăn lành mạnh. "
        "Kiwi được nhập khẩu và bảo quản đúng chuẩn để giữ độ tươi ngon tự nhiên."
    ),
    "kiwi xanh newzealand": (
        "Kiwi xanh Newzealand có vị chua ngọt cân bằng, thơm nhẹ và nhiều nước. "
        "Phần thịt xanh mát chứa nhiều chất xơ, hỗ trợ tiêu hóa và bổ sung vitamin mỗi ngày. "
        "Sản phẩm được tuyển chọn đồng đều, đảm bảo độ tươi trước khi giao."
    ),
    "kiwi vàng đài loan": (
        "Kiwi vàng Đài Loan có hương vị ngọt dịu, ruột vàng mềm và dễ ăn. "
        "Trái kiwi giàu dinh dưỡng, đặc biệt là vitamin C và chất xơ tốt cho cơ thể. "
        "Phù hợp ăn trực tiếp, làm sinh tố hoặc dùng trong bữa phụ hằng ngày."
    ),
}


def init_product_descriptions():
    """Initialize product descriptions command"""
    try:
        products = Product.query.filter_by(is_active=True).all()

        updated_count = 0
        custom_count = 0
        generic_count = 0

        for product in products:
            current_description = (product.description or "").strip()
            if current_description:
                continue

            key = normalize_name(product.name)
            if key in CUSTOM_DESCRIPTIONS:
                product.description = CUSTOM_DESCRIPTIONS[key]
                custom_count += 1
            else:
                product.description = build_generic_description(product.name)
                generic_count += 1

            updated_count += 1

        db.session.commit()

        print("✅ Đã cập nhật mô tả sản phẩm")
        print(f"- Tổng sản phẩm được cập nhật: {updated_count}")
        print(f"- Mô tả tùy chỉnh: {custom_count}")
        print(f"- Mô tả tự động: {generic_count}")
        return True
    except Exception as e:
        print(f"❌ Lỗi: {str(e)}")
        return False


if __name__ == "__main__":
    from app import create_app
    app = create_app()
    with app.app_context():
        init_product_descriptions()
