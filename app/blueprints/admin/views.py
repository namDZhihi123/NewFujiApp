"""
Admin views for management functionality
"""
from flask import render_template, request, jsonify, redirect, url_for, flash, session
from app.blueprints.admin import admin_bp
from app.auth import admin_required_web as admin_required, get_current_user, hash_password
from app.models import Product, Category, Order, User, Role
from app.models.product import ProductStock
from app.repositories.product_repo import ProductRepository
from app.repositories.category_repo import CategoryRepository 
from app.repositories.order_repo import OrderRepository
from app.services.product_sale_service import ProductSaleService
from app.db import get_session, close_session
from app.extensions import db, csrf
from datetime import datetime, timedelta
from sqlalchemy import func, or_


@admin_bp.route('/login')
def admin_login():
    """Admin login page - redirect to main login with admin check"""
    from flask import redirect, url_for
    return redirect(url_for('site.login', next=url_for('admin.dashboard')))


@admin_bp.before_request
def check_admin_access():
    """Check admin access for all admin routes except login"""
    from flask import request, redirect, url_for, flash
    
    # Allow access to login page
    if request.endpoint == 'admin.admin_login':
        return
        
    # Check if user is logged in and is admin
    user = get_current_user()
    if not user:
        flash('Vui lòng đăng nhập để tiếp tục', 'error')
        return redirect(url_for('admin.admin_login'))
    
    if not user.is_admin():
        flash('Bạn không có quyền truy cập trang quản trị', 'error')
        return redirect(url_for('site.home'))


@admin_bp.route('/')
@admin_required
def dashboard():
    """Admin dashboard with statistics"""
    session_db = get_session()
    try:
        # Get basic statistics
        total_products = session_db.query(Product).count()
        total_orders = session_db.query(Order).count()
        total_users = session_db.query(User).filter(User.role_code == 'customer').count()
        
        # Recent orders (last 30 days)
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        recent_orders = session_db.query(Order).filter(
            Order.created_at >= thirty_days_ago
        ).count()
        
        # Total revenue (last 30 days) - completed or paid (incl. MoMo)
        revenue_result = session_db.query(func.sum(Order.grand_total)).filter(
            Order.created_at >= thirty_days_ago,
            or_(
                Order.status == 'completed',
                Order.payment_status.in_(['paid', 'momo_paid', 'mock_paid'])
            )
        ).scalar()
        total_revenue = float(revenue_result or 0)
        
        # Recent orders for display
        recent_orders_list = session_db.query(Order).order_by(
            Order.created_at.desc()
        ).limit(10).all()
        
        # Get sale statistics
        sale_service = ProductSaleService(session_db)
        sale_stats = sale_service.get_sale_statistics()
        
        # Auto update sale status
        sale_service.auto_update_sale_status()
        
        stats = {
            'total_products': total_products,
            'total_orders': total_orders,
            'total_users': total_users,
            'recent_orders': recent_orders,
            'total_revenue': total_revenue,
            'recent_orders_list': recent_orders_list,  # Pass the objects directly
            'sale_stats': sale_stats
        }
        
        return render_template('admin/dashboard.html', stats=stats)
        
    finally:
        close_session(session_db)


@admin_bp.route('/products')
@admin_required
def products():
    """Product management page"""
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '', type=str)
    per_page = 20
    
    session_db = get_session()
    try:
        product_repo = ProductRepository(session_db)
        products_data, total = product_repo.get_admin_products(search, page, per_page)
        
        # Get categories for filter/form
        categories = session_db.query(Category).filter(Category.is_active == True).all()
        
        return render_template('admin/products.html', 
                             products=products_data,
                             categories=[cat.to_dict() for cat in categories],
                             total=total,
                             page=page,
                             per_page=per_page,
                             search=search)
    finally:
        close_session(session_db)


@admin_bp.route('/products/create', methods=['GET', 'POST'])
@csrf.exempt
@admin_required
def create_product():
    """Create new product"""
    if request.method == 'GET':
        session_db = get_session()
        try:
            categories = session_db.query(Category).filter(Category.is_active == True).all()
            return render_template('admin/product_form.html', 
                                 categories=[cat.to_dict() for cat in categories],
                                 product=None)
        finally:
            close_session(session_db)
    
    # Handle POST request
    data = request.get_json()
    if not data:
        return jsonify({'success': False, 'message': 'Dữ liệu không hợp lệ'}), 400
    
    session_db = get_session()
    try:
        # Validate required fields
        if not data.get('name'):
            return jsonify({'success': False, 'message': 'Tên sản phẩm là bắt buộc'}), 400
        
        if not data.get('price'):
            return jsonify({'success': False, 'message': 'Giá sản phẩm là bắt buộc'}), 400
        
        # Create new product
        product = Product(
            name=data['name'],
            short_desc=data.get('short_desc'),
            price=float(data['price']),
            sale_price=float(data['sale_price']) if data.get('sale_price') else None,
            image_url=data.get('image_url'),
            is_active=data.get('is_active', True)
        )
        
        # Generate slug from name
        from app.utils.slugs import slugify
        base_slug = slugify(product.name) or ''
        slug = base_slug
        if slug:
            # Ensure unique slug
            suffix = 2
            while session_db.query(Product).filter(Product.slug == slug).first() is not None:
                slug = f"{base_slug}-{suffix}"
                suffix += 1
        product.slug = slug or None
        
        session_db.add(product)
        session_db.flush()  # Get the ID
        
        # Add categories if provided
        if data.get('categories'):
            category_ids = [int(cat_id) for cat_id in data['categories']]
            categories = session_db.query(Category).filter(Category.id.in_(category_ids)).all()
            product.categories = categories
        
        # Create initial stock record
        qty_on_hand = int(data.get('qty_on_hand', 0))
        stock = ProductStock(
            product_id=product.id,
            qty_on_hand=qty_on_hand
        )
        session_db.add(stock)
        
        session_db.commit()
        return jsonify({'success': True, 'message': 'Sản phẩm đã được tạo thành công'})
        
    except ValueError as e:
        session_db.rollback()
        return jsonify({'success': False, 'message': 'Dữ liệu giá không hợp lệ'}), 400
    except Exception as e:
        session_db.rollback()
        return jsonify({'success': False, 'message': f'Lỗi tạo sản phẩm: {str(e)}'}), 500
    finally:
        close_session(session_db)


@admin_bp.route('/products/<int:product_id>/edit', methods=['GET', 'POST'])
@csrf.exempt
@admin_required
def edit_product(product_id):
    """Edit existing product"""
    session_db = get_session()
    try:
        product = session_db.query(Product).get(product_id)
        if not product:
            flash('Không tìm thấy sản phẩm', 'error')
            return redirect(url_for('admin.products'))
        
        if request.method == 'GET':
            categories = session_db.query(Category).filter(Category.is_active == True).all()
            product_dict = product.to_dict(include_relations=True)
            
            # Ensure stock data is included
            if not product_dict.get('stock') and product.stock:
                product_dict['stock'] = product.stock.to_dict()
            elif not product_dict.get('stock'):
                product_dict['stock'] = {'qty_on_hand': 0, 'in_stock': False}
            
            # Get page number from referrer to preserve pagination
            page = request.args.get('page', 1, type=int)
                
            return render_template('admin/product_form.html',
                                 categories=[cat.to_dict() for cat in categories],
                                 product=product_dict,
                                 page=page)
        
        # Handle POST request - update product
        data = request.get_json()
        if not data:
            return jsonify({'success': False, 'message': 'Dữ liệu không hợp lệ'}), 400
        
        try:
            # Update basic fields
            if 'name' in data:
                product.name = data['name']
                # Update slug if name changes
                from app.utils.slugs import slugify
                base_slug = slugify(product.name) or ''
                slug = base_slug
                if slug:
                    suffix = 2
                    while session_db.query(Product).filter(Product.slug == slug, Product.id != product.id).first() is not None:
                        slug = f"{base_slug}-{suffix}"
                        suffix += 1
                product.slug = slug or product.slug
            if 'short_desc' in data:
                product.short_desc = data['short_desc']
            if 'price' in data:
                product.price = float(data['price'])
            if 'sale_price' in data and data['sale_price']:
                product.sale_price = float(data['sale_price'])
            else:
                product.sale_price = None
            if 'image_url' in data:
                product.image_url = data['image_url']
            if 'is_active' in data:
                product.is_active = bool(data['is_active'])
            
            # Update categories
            if 'categories' in data:
                category_ids = [int(cat_id) for cat_id in data['categories']] if data['categories'] else []
                categories = session_db.query(Category).filter(Category.id.in_(category_ids)).all()
                product.categories = categories
            
            # Update stock
            if 'qty_on_hand' in data:
                if product.stock:
                    product.stock.qty_on_hand = int(data['qty_on_hand'])
                else:
                    # Create stock record if doesn't exist
                    stock = ProductStock(
                        product_id=product.id,
                        qty_on_hand=int(data['qty_on_hand'])
                    )
                    session_db.add(stock)
            
            session_db.commit()
            return jsonify({'success': True, 'message': 'Sản phẩm đã được cập nhật thành công'})
            
        except ValueError as e:
            session_db.rollback()
            return jsonify({'success': False, 'message': 'Dữ liệu giá không hợp lệ'}), 400
        except Exception as e:
            session_db.rollback()
            return jsonify({'success': False, 'message': f'Lỗi cập nhật sản phẩm: {str(e)}'}), 500
        
    finally:
        close_session(session_db)


@admin_bp.route('/products/<int:product_id>/delete', methods=['POST'])
@csrf.exempt
@admin_required
def delete_product(product_id):
    """Delete product"""
    session_db = get_session()
    try:
        product = session_db.query(Product).get(product_id)
        if not product:
            return jsonify({'success': False, 'message': 'Không tìm thấy sản phẩm'}), 404
        
        # Soft delete by setting is_active = False
        product.is_active = False
        session_db.commit()
        
        return jsonify({'success': True, 'message': 'Sản phẩm đã được xóa'})
        
    except Exception as e:
        session_db.rollback()
        return jsonify({'success': False, 'message': str(e)}), 400
    finally:
        close_session(session_db)


@admin_bp.route('/orders')
@admin_required
def orders():
    """Order management page"""
    page = request.args.get('page', 1, type=int)
    status = request.args.get('status', '', type=str)
    per_page = 20
    
    session_db = get_session()
    try:
        order_repo = OrderRepository(session_db)
        orders, total = order_repo.get_orders_for_admin(page, per_page, status)
        
        return render_template('admin/orders.html',
                             orders=orders,
                             total=total,
                             page=page,
                             per_page=per_page,
                             status=status)
    finally:
        close_session(session_db)


@admin_bp.route('/orders/<int:order_id>')
@admin_required
def order_detail(order_id):
    """Order detail page"""
    
    session_db = get_session()
    try:
        order = session_db.query(Order).get(order_id)
        if not order:
            flash('Không tìm thấy đ�n hàng', 'error')
            return redirect(url_for('admin.orders'))
        
        # Pass the order object directly instead of converting to dict
        # This preserves datetime objects for template strftime usage
        return render_template('admin/order_detail.html', 
                             order=order)
        
    finally:
        close_session(session_db)


@admin_bp.route('/orders/<int:order_id>/status', methods=['POST'])
@csrf.exempt
@admin_required
def update_order_status(order_id):
    """Update order status via AJAX"""
    session_db = get_session()
    try:
        # Get order
        order = session_db.query(Order).get(order_id)
        if not order:
            return jsonify({'success': False, 'message': 'Không tìm thấy đơn hàng'}), 404

        # Get new status from request
        data = request.get_json()
        if not data or 'status' not in data:
            return jsonify({'success': False, 'message': 'Dữ liệu không hợp lệ'}), 400
        
        new_status = data['status']
        
        # Validate status
        valid_statuses = ['pending', 'waiting_admin_confirmation', 'pending_payment', 'confirmed', 'fulfilled', 'cancelled']
        if new_status not in valid_statuses:
            return jsonify({'success': False, 'message': 'Trạng thái không hợp lệ'}), 400
        
        # Update order status using repository
        order_repo = OrderRepository(session_db)
        success = order_repo.update_order_status(order_id, new_status)
        
        if success:
            session_db.commit()
            status_text = {
                'pending': 'chờ xử lý',
                'waiting_admin_confirmation': 'chờ xác nhận',
                'confirmed': 'đã xác nhận',
                'fulfilled': 'đang giao hàng',
                'cancelled': 'đã hủy'
            }
            return jsonify({
                'success': True, 
                'message': f'Đơn hàng đã được cập nhật thành {status_text.get(new_status, new_status)}'
            })
        else:
            return jsonify({'success': False, 'message': 'Không thể cập nhật trạng thái đơn hàng'}), 400
            
    except Exception as e:
        session_db.rollback()
        return jsonify({'success': False, 'message': f'Lỗi hệ thống: {str(e)}'}), 500
    finally:
        close_session(session_db)


@admin_bp.route('/orders/<order_code>/confirm', methods=['POST'])
@csrf.exempt
@admin_required
def confirm_order(order_code):
    """Admin confirms order (moves from pending to confirmed)"""
    session_db = get_session()
    try:
        order = session_db.query(Order).filter_by(order_code=order_code).first()
        if not order:
            return jsonify({'success': False, 'error': 'Không tìm thấy đơn hàng'}), 404
        
        if order.status not in ['pending', 'waiting_admin_confirmation', 'pending_payment']:
            return jsonify({'success': False, 'error': f'Đơn hàng đang ở trạng thái {order.status}, không thể xác nhận'}), 400
        
        # Update order status to confirmed
        order.status = 'confirmed'
        session_db.commit()
        
        return jsonify({'success': True, 'message': 'Đã xác nhận đơn hàng!'})
    except Exception as e:
        session_db.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        close_session(session_db)


@admin_bp.route('/orders/<order_code>/mark-fulfilled', methods=['POST'])
@csrf.exempt
@admin_required
def mark_fulfilled(order_code):
    """Admin marks order as fulfilled (processing completed)"""
    session_db = get_session()
    try:
        order = session_db.query(Order).filter_by(order_code=order_code).first()
        if not order:
            return jsonify({'success': False, 'error': 'Không tìm thấy đơn hàng'}), 404
        
        if order.status != 'confirmed':
            return jsonify({'success': False, 'error': f'Đơn hàng đang ở trạng thái {order.status}, không thể bắt đầu giao hàng'}), 400
        
        # Update order status to fulfilled
        order.status = 'fulfilled'
        session_db.commit()
        
        return jsonify({'success': True, 'message': 'Đã bắt đầu giao hàng!'})
    except Exception as e:
        session_db.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        close_session(session_db)

# DEPRECATED: Admin mark delivered route - no longer needed
# Users now confirm receipt directly from fulfilled status
"""
@admin_bp.route('/orders/<order_code>/mark-delivered', methods=['POST'])
@csrf.exempt
@admin_required
def mark_delivered(order_code):
    \"\"\"Admin marks order as delivered\"\"\"
    session_db = get_session()
    try:
        order = session_db.query(Order).filter_by(order_code=order_code).first()
        if not order:
            return jsonify({'success': False, 'error': 'Không tìm thấy đơn hàng'}), 404
        
        if order.status != 'fulfilled':
            return jsonify({'success': False, 'error': f'Đơn hàng đang ở trạng thái {order.status}, không thể đánh dấu đã giao'}), 400
        
        # Mark as delivered by setting transfer_confirmed = True
        from datetime import datetime
        order.transfer_confirmed = True
        order.transfer_confirmed_at = datetime.utcnow()
        session_db.commit()
        
        return jsonify({'success': True, 'message': 'Đã đánh dấu đơn hàng đã giao hàng!'})
    except Exception as e:
        session_db.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        close_session(session_db)
"""


# DEPRECATED: Admin mark received route - no longer needed  
# Users now confirm receipt directly from fulfilled status
"""
@admin_bp.route('/orders/<order_code>/mark-received', methods=['POST'])
@admin_bp.route('/orders/<order_code>/mark-received', methods=['POST'])
@csrf.exempt
@admin_required
def mark_received(order_code):
    \"\"\"Admin marks that customer has received the order\"\"\"
    session_db = get_session()
    try:
        order = session_db.query(Order).filter_by(order_code=order_code).first()
        if not order:
            return jsonify({'success': False, 'error': 'Không tìm thấy đơn hàng'}), 404
        
        if order.status != 'fulfilled' or not order.transfer_confirmed:
            return jsonify({'success': False, 'error': 'Đơn hàng chưa được giao, không thể xác nhận đã nhận'}), 400
        
        # For COD orders, mark payment as completed when customer receives
        if order.payment_method == 'COD':
            order.payment_status = 'mock_paid'
        
        session_db.commit()
        
        return jsonify({'success': True, 'message': 'Đã xác nhận khách hàng đã nhận hàng!'})
    except Exception as e:
        session_db.rollback()
        return jsonify({'success': False, 'error': str(e)}), 500
    finally:
        close_session(session_db)
"""


@admin_bp.route('/product-sales')
@admin_required
def product_sales():
    """Product sale management page"""
    page = request.args.get('page', 1, type=int)
    search = request.args.get('search', '', type=str)
    category_id = request.args.get('category_id', '', type=str)
    sale_status = request.args.get('sale_status', '', type=str)
    per_page = 20
    
    session_db = get_session()
    try:
        query = session_db.query(Product).filter(Product.is_active == True)
        
        # Search filter
        if search:
            query = query.filter(Product.name.ilike(f'%{search}%'))
        
        # Category filter
        if category_id:
            query = query.join(Product.categories).filter(Category.id == category_id)
        
        # Sale status filter
        if sale_status == 'on_sale':
            query = query.filter(Product.sale_active == True)
        elif sale_status == 'not_on_sale':
            query = query.filter(Product.sale_active == False)
        
        total = query.count()
        products = query.order_by(Product.name).offset(
            (page - 1) * per_page
        ).limit(per_page).all()
        
        # Get categories for filter
        categories = session_db.query(Category).filter(Category.is_active == True).all()
        
        return render_template('admin/product_sales.html',
                             products=[p.to_dict(include_relations=True) for p in products],
                             categories=[cat.to_dict() for cat in categories],
                             total=total,
                             page=page,
                             per_page=per_page,
                             search=search,
                             category_id=category_id,
                             sale_status=sale_status)
    finally:
        close_session(session_db)


@admin_bp.route('/product-sales/<int:product_id>/set-sale', methods=['POST'])
@csrf.exempt
@admin_required
def set_product_sale(product_id):
    """Set sale price for a product"""
    data = request.get_json()
    session_db = get_session()
    try:
        sale_service = ProductSaleService(session_db)
        
        sale_price = data.get('sale_price')
        sale_start = data.get('sale_start')
        sale_end = data.get('sale_end')
        
        # Parse dates
        start_date = None
        end_date = None
        
        if sale_start:
            try:
                start_date = datetime.fromisoformat(sale_start.replace('Z', '+00:00'))
            except ValueError:
                return jsonify({'success': False, 'message': 'Định dạng ngày bắt đầu không hợp lệ'}), 400
        
        if sale_end:
            try:
                end_date = datetime.fromisoformat(sale_end.replace('Z', '+00:00'))
            except ValueError:
                return jsonify({'success': False, 'message': 'Định dạng ngày kết thúc không hợp lệ'}), 400
        
        # Update product using service
        product = sale_service.set_product_sale(product_id, sale_price, start_date, end_date)
        
        return jsonify({
            'success': True, 
            'message': 'Đã thiết lập giá khuyến mãi thành công',
            'product': product.to_dict()
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400
    except Exception as e:
        session_db.rollback()
        return jsonify({'success': False, 'message': 'Có lỗi xảy ra: ' + str(e)}), 400
    finally:
        close_session(session_db)


@admin_bp.route('/product-sales/<int:product_id>/remove-sale', methods=['POST'])
@csrf.exempt
@admin_required
def remove_product_sale(product_id):
    """Remove sale price from a product"""
    session_db = get_session()
    try:
        sale_service = ProductSaleService(session_db)
        product = sale_service.remove_product_sale(product_id)
        
        return jsonify({
            'success': True, 
            'message': 'Đã xóa giá khuyến mãi thành công',
            'product': product.to_dict()
        })
        
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400
    except Exception as e:
        session_db.rollback()
        return jsonify({'success': False, 'message': 'Có lỗi xảy ra: ' + str(e)}), 400
    finally:
        close_session(session_db)


@admin_bp.route('/product-sales/bulk-actions', methods=['POST'])
@csrf.exempt
@admin_required
def bulk_sale_actions():
    """Bulk actions for product sales"""
    data = request.get_json()
    product_ids = data.get('product_ids', [])
    action = data.get('action')
    
    if not product_ids:
        return jsonify({'success': False, 'message': 'Không có sản phẩm nào được chọn'}), 400
    
    session_db = get_session()
    try:
        sale_service = ProductSaleService(session_db)
        
        if action == 'remove_sale':
            count = sale_service.bulk_remove_sales(product_ids)
            return jsonify({
                'success': True, 
                'message': f'Đã xóa giá khuyến mãi cho {count} sản phẩm'
            })
        
        elif action == 'activate_sale':
            count = sale_service.bulk_activate_sales(product_ids)
            return jsonify({
                'success': True, 
                'message': f'Đã kích hoạt khuyến mãi cho {count} sản phẩm'
            })
        
        elif action == 'deactivate_sale':
            count = sale_service.bulk_deactivate_sales(product_ids)
            return jsonify({
                'success': True, 
                'message': f'Đã tạm dừng khuyến mãi cho {count} sản phẩm'
            })
        
        else:
            return jsonify({'success': False, 'message': 'Hành động không hợp lệ'}), 400
            
    except Exception as e:
        session_db.rollback()
        return jsonify({'success': False, 'message': 'Có lỗi xảy ra: ' + str(e)}), 400
    finally:
        close_session(session_db)


@admin_bp.route('/product-sales/auto-update', methods=['POST'])
@csrf.exempt
@admin_required
def auto_update_sales():
    """Auto update product sale status based on dates"""
    session_db = get_session()
    try:
        sale_service = ProductSaleService(session_db)
        updated_count = sale_service.auto_update_sale_status()
        
        return jsonify({
            'success': True, 
            'message': f'Đã cập nhật trạng thái cho {updated_count} sản phẩm',
            'updated_count': updated_count
        })
        
    except Exception as e:
        session_db.rollback()
        return jsonify({'success': False, 'message': 'Có lỗi xảy ra: ' + str(e)}), 400
    finally:
        close_session(session_db)


@admin_bp.route('/product-sales/statistics')
@admin_required
def sale_statistics():
    """Get sale statistics"""
    session_db = get_session()
    try:
        sale_service = ProductSaleService(session_db)
        stats = sale_service.get_sale_statistics()
        
        return jsonify({
            'success': True,
            'stats': stats
        })
        
    except Exception as e:
        return jsonify({'success': False, 'message': 'Có lỗi xảy ra: ' + str(e)}), 400
    finally:
        close_session(session_db)


# ============================================
# SUPPLIER MANAGEMENT
# ============================================

@admin_bp.route('/suppliers')
@admin_required
def suppliers():
    """List all suppliers"""
    from app.repositories.supplier_repo import supplier_repo
    suppliers_list = supplier_repo.get_all_suppliers(include_inactive=True)
    return render_template('admin/suppliers.html', suppliers=suppliers_list)


@admin_bp.route('/suppliers/create', methods=['GET', 'POST'])
@admin_required
def supplier_create():
    """Create new supplier"""
    from app.repositories.supplier_repo import supplier_repo
    
    if request.method == 'POST':
        try:
            supplier_repo.create_supplier(
                name=request.form.get('name'),
                phone=request.form.get('phone'),
                address=request.form.get('address'),
                country=request.form.get('country')
            )
            db.session.commit()
            flash('Thêm nhà cung cấp thành công!', 'success')
            return redirect(url_for('admin.suppliers'))
        except Exception as e:
            db.session.rollback()
            flash(f'Lỗi: {str(e)}', 'error')
    
    return render_template('admin/supplier_form.html', supplier=None)


@admin_bp.route('/suppliers/<int:supplier_id>/edit', methods=['GET', 'POST'])
@admin_required
def supplier_edit(supplier_id):
    """Edit supplier"""
    from app.repositories.supplier_repo import supplier_repo
    
    supplier = supplier_repo.get_by_id(supplier_id)
    if not supplier:
        flash('Không tìm thấy nhà cung cấp', 'error')
        return redirect(url_for('admin.suppliers'))
    
    if request.method == 'POST':
        try:
            supplier_repo.update_supplier(
                supplier_id,
                name=request.form.get('name'),
                phone=request.form.get('phone'),
                address=request.form.get('address'),
                country=request.form.get('country'),
                is_active=request.form.get('is_active') == 'on'
            )
            db.session.commit()
            flash('Cập nhật nhà cung cấp thành công!', 'success')
            return redirect(url_for('admin.suppliers'))
        except Exception as e:
            db.session.rollback()
            flash(f'Lỗi: {str(e)}', 'error')
    
    return render_template('admin/supplier_form.html', supplier=supplier)


@admin_bp.route('/suppliers/<int:supplier_id>/toggle', methods=['POST'])
@admin_required
def supplier_toggle(supplier_id):
    """Toggle supplier active status"""
    from app.repositories.supplier_repo import supplier_repo
    
    try:
        supplier = supplier_repo.toggle_active(supplier_id)
        if supplier:
            db.session.commit()
            status = 'kích hoạt' if supplier.is_active else 'vô hiệu hóa'
            return jsonify({'success': True, 'message': f'Đã {status} nhà cung cấp'})
        return jsonify({'success': False, 'message': 'Không tìm thấy nhà cung cấp'}), 404
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 400


@admin_bp.route('/suppliers/<int:supplier_id>/detail')
@admin_required
def supplier_detail(supplier_id):
    """View supplier details and documents"""
    from app.repositories.supplier_repo import supplier_repo
    from app.models.supplier_document import SupplierDocument
    
    supplier = supplier_repo.get_by_id(supplier_id)
    if not supplier:
        flash('Không tìm thấy nhà cung cấp', 'error')
        return redirect(url_for('admin.suppliers'))
    
    # Get documents
    documents = SupplierDocument.query.filter_by(
        supplier_id=supplier_id,
        is_active=True
    ).order_by(SupplierDocument.created_at.desc()).all()
    
    return render_template('admin/supplier_detail.html', 
                         supplier=supplier, 
                         documents=documents,
                         document_types=SupplierDocument.get_document_types())


@admin_bp.route('/suppliers/<int:supplier_id>/documents/add', methods=['GET', 'POST'])
@admin_required
def supplier_document_add(supplier_id):
    """Add document to supplier"""
    from app.repositories.supplier_repo import supplier_repo
    from app.models.supplier_document import SupplierDocument
    from werkzeug.utils import secure_filename
    import os
    from datetime import datetime as dt
    
    supplier = supplier_repo.get_by_id(supplier_id)
    if not supplier:
        flash('Không tìm thấy nhà cung cấp', 'error')
        return redirect(url_for('admin.suppliers'))
    
    if request.method == 'POST':
        try:
            # Create document record
            doc = SupplierDocument(
                supplier_id=supplier_id,
                document_type=request.form.get('document_type'),
                document_name=request.form.get('document_name'),
                issuing_authority=request.form.get('issuing_authority'),
                description=request.form.get('description'),
                is_verified=request.form.get('is_verified') == 'on'
            )
            
            # Handle dates
            if request.form.get('issue_date'):
                doc.issue_date = dt.strptime(request.form.get('issue_date'), '%Y-%m-%d').date()
            if request.form.get('expiry_date'):
                doc.expiry_date = dt.strptime(request.form.get('expiry_date'), '%Y-%m-%d').date()
            
            # Handle file upload
            if 'document_file' in request.files:
                file = request.files['document_file']
                if file and file.filename:
                    filename = secure_filename(file.filename)
                    # Create upload directory if not exists
                    upload_dir = os.path.join('app', 'static', 'uploads', 'supplier_documents')
                    os.makedirs(upload_dir, exist_ok=True)
                    
                    # Save with unique name
                    timestamp = dt.now().strftime('%Y%m%d_%H%M%S')
                    unique_filename = f"{supplier_id}_{timestamp}_{filename}"
                    file_path = os.path.join(upload_dir, unique_filename)
                    file.save(file_path)
                    
                    # Store relative path
                    doc.file_path = f"/static/uploads/supplier_documents/{unique_filename}"
            
            # Or handle URL
            if request.form.get('file_url'):
                doc.file_url = request.form.get('file_url')
            
            db.session.add(doc)
            db.session.commit()
            
            flash('Thêm giấy tờ thành công!', 'success')
            return redirect(url_for('admin.supplier_detail', supplier_id=supplier_id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Lỗi: {str(e)}', 'error')
    
    return render_template('admin/supplier_document_form.html', 
                         supplier=supplier,
                         document=None,
                         document_types=SupplierDocument.get_document_types())


@admin_bp.route('/suppliers/<int:supplier_id>/documents/<int:doc_id>/edit', methods=['GET', 'POST'])
@admin_required
def supplier_document_edit(supplier_id, doc_id):
    """Edit supplier document"""
    from app.repositories.supplier_repo import supplier_repo
    from app.models.supplier_document import SupplierDocument
    from werkzeug.utils import secure_filename
    import os
    from datetime import datetime as dt
    
    supplier = supplier_repo.get_by_id(supplier_id)
    document = SupplierDocument.query.get(doc_id)
    
    if not supplier or not document or document.supplier_id != supplier_id:
        flash('Không tìm thấy giấy tờ', 'error')
        return redirect(url_for('admin.suppliers'))
    
    if request.method == 'POST':
        try:
            document.document_type = request.form.get('document_type')
            document.document_name = request.form.get('document_name')
            document.issuing_authority = request.form.get('issuing_authority')
            document.description = request.form.get('description')
            document.is_verified = request.form.get('is_verified') == 'on'
            
            # Handle dates
            if request.form.get('issue_date'):
                document.issue_date = dt.strptime(request.form.get('issue_date'), '%Y-%m-%d').date()
            if request.form.get('expiry_date'):
                document.expiry_date = dt.strptime(request.form.get('expiry_date'), '%Y-%m-%d').date()
            
            # Handle file upload
            if 'document_file' in request.files:
                file = request.files['document_file']
                if file and file.filename:
                    filename = secure_filename(file.filename)
                    upload_dir = os.path.join('app', 'static', 'uploads', 'supplier_documents')
                    os.makedirs(upload_dir, exist_ok=True)
                    
                    timestamp = dt.now().strftime('%Y%m%d_%H%M%S')
                    unique_filename = f"{supplier_id}_{timestamp}_{filename}"
                    file_path = os.path.join(upload_dir, unique_filename)
                    file.save(file_path)
                    
                    document.file_path = f"/static/uploads/supplier_documents/{unique_filename}"
            
            if request.form.get('file_url'):
                document.file_url = request.form.get('file_url')
            
            db.session.commit()
            flash('Cập nhật giấy tờ thành công!', 'success')
            return redirect(url_for('admin.supplier_detail', supplier_id=supplier_id))
            
        except Exception as e:
            db.session.rollback()
            flash(f'Lỗi: {str(e)}', 'error')
    
    return render_template('admin/supplier_document_form.html',
                         supplier=supplier,
                         document=document,
                         document_types=SupplierDocument.get_document_types())


@admin_bp.route('/suppliers/<int:supplier_id>/documents/<int:doc_id>/delete', methods=['POST'])
@admin_required
def supplier_document_delete(supplier_id, doc_id):
    """Delete supplier document"""
    from app.models.supplier_document import SupplierDocument
    
    document = SupplierDocument.query.get(doc_id)
    if not document or document.supplier_id != supplier_id:
        return jsonify({'success': False, 'message': 'Không tìm thấy giấy tờ'}), 404
    
    try:
        # Soft delete
        document.is_active = False
        db.session.commit()
        return jsonify({'success': True, 'message': 'Đã xóa giấy tờ'})
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 400


# ============================================
# INVENTORY MANAGEMENT
# ============================================

@admin_bp.route('/inventory')
@admin_required
def inventory_overview():
    """Inventory overview dashboard"""
    from app.services.stock_service import stock_service
    from app.models.product import ProductStock
    from app.models.stock_movement import StockMovement, MovementType

    # Ensure historical customer purchases are visible in stock history
    stock_service.sync_missing_sale_movements_from_orders()
    
    # Get all products with stock information
    products_with_stock = db.session.query(Product, ProductStock)\
        .outerjoin(ProductStock)\
        .filter(Product.is_active == True)\
        .order_by(Product.name).all()
    
    # Stock summary
    total_products = len(products_with_stock)
    in_stock_count = sum(1 for p, s in products_with_stock if s and s.qty_on_hand > 0)
    out_of_stock_count = sum(1 for p, s in products_with_stock if not s or s.qty_on_hand == 0)
    low_stock_count = sum(1 for p, s in products_with_stock if s and s.qty_on_hand > 0 and s.qty_on_hand <= 10)
    
    total_quantity = sum(s.qty_on_hand if s else 0 for p, s in products_with_stock)
    
    # Recent movements (last 10)
    recent_movements = StockMovement.query\
        .order_by(StockMovement.created_at.desc())\
        .limit(10).all()
    
    # Today's movements
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    today_in = db.session.query(func.sum(StockMovement.quantity))\
        .filter(
            StockMovement.movement_type == MovementType.IN,
            StockMovement.created_at >= today_start
        ).scalar() or 0
    
    today_out = db.session.query(func.sum(StockMovement.quantity))\
        .filter(
            StockMovement.movement_type == MovementType.OUT,
            StockMovement.created_at >= today_start
        ).scalar() or 0
    
    # Low stock products
    low_stock_products = [(p, s) for p, s in products_with_stock 
                         if s and s.qty_on_hand > 0 and s.qty_on_hand <= 10]
    
    stats = {
        'total_products': total_products,
        'in_stock_count': in_stock_count,
        'out_of_stock_count': out_of_stock_count,
        'low_stock_count': low_stock_count,
        'total_quantity': total_quantity,
        'today_in': today_in,
        'today_out': today_out
    }
    
    return render_template('admin/inventory_overview.html',
                         products_with_stock=products_with_stock,
                         stats=stats,
                         recent_movements=recent_movements,
                         low_stock_products=low_stock_products)


@admin_bp.route('/inventory/stock-in', methods=['GET', 'POST'])
@admin_required
def stock_in():
    """Stock in form"""
    from app.services.stock_service import stock_service
    from app.repositories.supplier_repo import supplier_repo
    from datetime import date
    
    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    suppliers_list = supplier_repo.get_all_active()
    today = date.today().isoformat()
    
    if request.method == 'POST':
        try:
            product_id = int(request.form.get('product_id'))
            quantity = int(request.form.get('quantity'))
            supplier_id = request.form.get('supplier_id')
            origin_country = request.form.get('origin_country')
            unit_cost = request.form.get('unit_cost')
            notes = request.form.get('notes')
            movement_date_str = request.form.get('movement_date')
            
            # Parse movement date
            movement_date = None
            if movement_date_str:
                from datetime import datetime
                movement_date = datetime.strptime(movement_date_str, '%Y-%m-%d')
            
            stock_service.stock_in(
                product_id=product_id,
                quantity=quantity,
                supplier_id=int(supplier_id) if supplier_id else None,
                origin_country=origin_country if origin_country else None,
                unit_cost=float(unit_cost) if unit_cost else None,
                notes=notes if notes else None,
                movement_date=movement_date
            )
            flash(f'Nhập kho thành công: {quantity} sản phẩm', 'success')
            return redirect(url_for('admin.stock_history'))
        except Exception as e:
            flash(f'Lỗi: {str(e)}', 'error')
    
    return render_template('admin/stock_in.html', products=products, suppliers=suppliers_list, today=today)


@admin_bp.route('/inventory/stock-out', methods=['GET', 'POST'])
@admin_required
def stock_out():
    """Stock out form (waste/adjustment)"""
    from app.services.stock_service import stock_service
    from app.models.product import ProductStock
    from datetime import date
    
    # Get products with stock
    products_with_stock = db.session.query(Product, ProductStock)\
        .join(ProductStock)\
        .filter(Product.is_active == True, ProductStock.qty_on_hand > 0)\
        .order_by(Product.name).all()
    
    today = date.today().isoformat()
    
    if request.method == 'POST':
        try:
            product_id = int(request.form.get('product_id'))
            quantity = int(request.form.get('quantity'))
            reason = request.form.get('reason', 'waste')
            notes = request.form.get('notes')
            movement_date_str = request.form.get('movement_date')
            
            # Parse movement date
            movement_date = None
            if movement_date_str:
                from datetime import datetime
                movement_date = datetime.strptime(movement_date_str, '%Y-%m-%d')
            
            result = stock_service.stock_out(
                product_id=product_id,
                quantity=quantity,
                reason=reason,
                notes=notes if notes else None,
                movement_date=movement_date
            )
            if result:
                flash(f'Xuất kho thành công: {quantity} sản phẩm', 'success')
                return redirect(url_for('admin.stock_history'))
            else:
                flash('Không đủ số lượng trong kho', 'error')
        except Exception as e:
            flash(f'Lỗi: {str(e)}', 'error')
    
    return render_template('admin/stock_out.html', products_with_stock=products_with_stock, today=today)


@admin_bp.route('/inventory/history')
@admin_required
def stock_history():
    """Stock movement history"""
    from app.services.stock_service import stock_service
    from app.repositories.supplier_repo import supplier_repo

    # Ensure historical customer purchases are visible in stock history
    stock_service.sync_missing_sale_movements_from_orders()
    
    # Filters
    product_id = request.args.get('product_id', type=int)
    movement_type = request.args.get('movement_type')
    reason = request.args.get('reason')
    supplier_id = request.args.get('supplier_id', type=int)
    page = request.args.get('page', 1, type=int)
    
    # Date filters
    start_date_str = request.args.get('start_date')
    end_date_str = request.args.get('end_date')
    start_date = datetime.strptime(start_date_str, '%Y-%m-%d') if start_date_str else None
    end_date = datetime.strptime(end_date_str, '%Y-%m-%d') if end_date_str else None
    
    result = stock_service.get_movement_history(
        product_id=product_id,
        movement_type=movement_type,
        reason=reason,
        supplier_id=supplier_id,
        start_date=start_date,
        end_date=end_date,
        page=page,
        per_page=20
    )
    
    products = Product.query.filter_by(is_active=True).order_by(Product.name).all()
    suppliers_list = supplier_repo.get_all_active()
    
    return render_template('admin/stock_history.html', 
                          movements=result['items'],
                          pagination=result,
                          products=products,
                          suppliers=suppliers_list,
                          filters={
                              'product_id': product_id,
                              'movement_type': movement_type,
                              'reason': reason,
                              'supplier_id': supplier_id,
                              'start_date': start_date_str,
                              'end_date': end_date_str
                          })


@admin_bp.route('/inventory/statistics')
@admin_required
def stock_statistics():
    """Stock statistics page"""
    from app.services.stock_service import stock_service
    
    # Date range filter
    period = request.args.get('period', '30')  # days
    if period == 'all':
        start_date = None
    else:
        start_date = datetime.utcnow() - timedelta(days=int(period))
    
    stats = stock_service.get_inventory_statistics(start_date=start_date)
    
    return render_template('admin/stock_stats.html', stats=stats, period=period)


# ============================================================================



