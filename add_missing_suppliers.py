"""Script to add missing suppliers based on product countries"""
from app import create_app
from app.extensions import db
from app.models.supplier import Supplier
from datetime import datetime

app = create_app()

# Danh sách nhà cung cấp cần thêm
new_suppliers = [
    {
        'name': 'NCC Trái cây Nam Phi',
        'phone': '0904567890',
        'address': '234 Điện Biên Phủ, Q3, TP.HCM',
        'country': 'Nam Phi'
    },
    {
        'name': 'Công ty TNHH Trái cây Hàn Quốc',
        'phone': '0905678901',
        'address': '567 Nguyễn Thị Minh Khai, Q1, TP.HCM',
        'country': 'Hàn Quốc'
    },
    {
        'name': 'NCC Trái cây Đài Loan',
        'phone': '0906789012',
        'address': '890 Cộng Hòa, Q.Tân Bình, TP.HCM',
        'country': 'Đài Loan'
    },
    {
        'name': 'Công ty TNHH Trái cây Thái Lan',
        'phone': '0907890123',
        'address': '321 Lý Thường Kiệt, Q10, TP.HCM',
        'country': 'Thái Lan'
    },
    {
        'name': 'NCC Trái cây Canada',
        'phone': '0908901234',
        'address': '654 Võ Văn Tần, Q3, TP.HCM',
        'country': 'Canada'
    },
    {
        'name': 'Công ty TNHH Trái cây New Zealand',
        'phone': '0909012345',
        'address': '987 Hai Bà Trưng, Q1, TP.HCM',
        'country': 'New Zealand'
    }
]

with app.app_context():
    try:
        # Kiểm tra xem nhà cung cấp đã tồn tại chưa
        for supplier_data in new_suppliers:
            existing = Supplier.query.filter_by(country=supplier_data['country']).first()
            
            if existing:
                print(f"✓ Nhà cung cấp {supplier_data['country']} đã tồn tại - bỏ qua")
                continue
            
            # Thêm nhà cung cấp mới
            supplier = Supplier(
                name=supplier_data['name'],
                phone=supplier_data['phone'],
                address=supplier_data['address'],
                country=supplier_data['country'],
                is_active=True,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            
            db.session.add(supplier)
            print(f"✓ Đã thêm nhà cung cấp: {supplier_data['name']} ({supplier_data['country']})")
        
        # Commit tất cả thay đổi
        db.session.commit()
        print("\n✅ Hoàn thành! Đã thêm tất cả nhà cung cấp còn thiếu.")
        
        # Hiển thị tổng số nhà cung cấp
        total_suppliers = Supplier.query.count()
        print(f"\nTổng số nhà cung cấp hiện tại: {total_suppliers}")
        
        # Hiển thị danh sách tất cả nhà cung cấp
        print("\n📋 Danh sách tất cả nhà cung cấp:")
        all_suppliers = Supplier.query.order_by(Supplier.country).all()
        for idx, s in enumerate(all_suppliers, 1):
            print(f"{idx}. {s.name} - {s.country} ({s.phone})")
            
    except Exception as e:
        db.session.rollback()
        print(f"\n❌ Lỗi: {str(e)}")
        raise
