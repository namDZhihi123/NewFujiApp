from flask import Blueprint, render_template, request, session, redirect, url_for, flash, jsonify
from app.extensions import csrf
from app.services.stock_service import StockService
from app.services.pricing_service import PricingService
from app.services.order_service import OrderService
from app.services.review_service import ReviewService
from app.services.momo_service import MoMoService
from app.repositories.category_repo import CategoryRepository
from app.repositories.product_repo import ProductRepository
from app.repositories.order_repo import OrderRepository
from app.repositories.review_repo import ReviewRepository
from app.blueprints.site.forms import ReviewForm, CheckoutForm, LoginForm, RegisterForm, ForgotPasswordForm, ResetPasswordForm
from app.models.user import User
from app.models.order import Order
from app.db import get_session, close_session
from app.auth import hash_password, check_password, get_current_user
from sqlalchemy.orm import sessionmaker
from datetime import timedelta
from sqlalchemy import text
from app.db import get_db_session
import uuid

from app.services.loyalty_service import LoyaltyService

site_bp = Blueprint('site', __name__)

# Utility functions
def get_cart_from_session():
    """Get cart items from session with current prices"""
    cart = session.get('cart', {})
    if not cart:
        return [], 0
    
    db_session = get_db_session()
    try:
        product_repo = ProductRepository(db_session)
        pricing_service = PricingService()
        items = []
        subtotal = 0
        
        for product_id, qty in cart.items():
            product = product_repo.get_by_id(int(product_id))
            if product:
                price = pricing_service.get_effective_price(product.id)
                line_total = float(price) * int(qty)  # Ensure both are proper numeric types
                items.append({
                    'product_id': product.id,
                    'name': product.name,
                    'slug': product.slug,
                    'image_url': product.image_url,
                    'unit_price': price,
                    'qty': qty,
                    'line_total': line_total
                })
                subtotal += line_total
        
        return items, subtotal
    finally:
        db_session.close()

def get_cart_count():
    """Get total items count in cart"""
    cart = session.get('cart', {})
    return sum(cart.values())

def calculate_shipping_fee(subtotal, province=None, district=None, ward=None):
    """Calculate shipping fee based on subtotal and location - DISABLED"""
    # Shipping fee removed - always return 0
    return 0

@site_bp.context_processor
def inject_globals():
    """Inject global variables into all templates"""
    db_session = get_db_session()
    try:
        category_repo = CategoryRepository(db_session)
        categories = category_repo.get_all_active()
        cart_count = get_cart_count()
        
        return {
            'categories': categories,
            'cart_count': cart_count
        }
    finally:
        db_session.close()

# Routes
@site_bp.route('/')
def home():
    """Home page with multiple sections"""
    db_session = get_db_session()
    try:
        product_repo = ProductRepository(db_session)
        pricing_service = PricingService()
        
        # Get products on sale
        sale_products = product_repo.get_products_on_sale(limit=8)
        
        # Get latest products
        latest_products = product_repo.get_latest_products(limit=8)
        
        # Get best selling products with fallback
        try:
            best_selling_products = product_repo.get_best_selling_products(limit=8)
        except Exception as e:
            # Fallback to latest products if no order data exists
            best_selling_products = product_repo.get_latest_products(limit=8)[:4]
        
        # Get top rated products with fallback
        try:
            top_rated_products = product_repo.get_top_rated_products(limit=8)
        except Exception as e:
            # Fallback to latest products if no rating data exists
            top_rated_products = product_repo.get_latest_products(limit=8)[-4:]
        
        # Get featured categories
        try:
            featured_categories = product_repo.get_featured_categories(limit=6)
        except Exception as e:
            # Fallback to all active categories
            category_repo = CategoryRepository(db_session)
            featured_categories = category_repo.get_all_active()[:6]
        
        # Add pricing info for all product lists
        all_product_lists = [sale_products, latest_products, best_selling_products, top_rated_products]
        
        for product_list in all_product_lists:
            for product in product_list:
                # Use sale_active from database for sale products
                if hasattr(product, 'sale_active') and product.sale_active and product.sale_price:
                    product.original_price = float(product.price)
                    product.price = float(product.sale_price)
                else:
                    effective_price = pricing_service.get_effective_price(product.id)
                    product.price = effective_price
                    product.original_price = effective_price

        # Loyalty personalization (by phone)
        current_user = get_current_user()
        phone_for_loyalty = None
        if current_user and getattr(current_user, 'phone', None):
            phone_for_loyalty = current_user.phone
        else:
            phone_for_loyalty = session.get('offer_phone')

        loyalty_points = 0
        loyalty_top_categories = []
        if phone_for_loyalty:
            try:
                loyalty_points = LoyaltyService.get_points_balance(db_session, phone_for_loyalty)
                loyalty_top_categories = LoyaltyService.get_top_categories(db_session, phone_for_loyalty, limit=4)
            except Exception:
                loyalty_points = 0
                loyalty_top_categories = []
        
        return render_template('site/home.html', 
                             sale_products=sale_products,
                             latest_products=latest_products,
                             best_selling_products=best_selling_products,
                             top_rated_products=top_rated_products,
                             featured_categories=featured_categories,
                             loyalty_points=loyalty_points,
                             loyalty_top_categories=loyalty_top_categories)
    finally:
        db_session.close()


@site_bp.route('/offers/subscribe', methods=['POST'])
def subscribe_offers():
    """Subscribe to promotions by phone number (homepage form)."""

    raw_phone = (request.form.get('phone') or '').strip()
    normalized = ''.join(ch for ch in raw_phone if ch.isdigit())

    # Basic Vietnamese phone validation (10-11 digits)
    if not (10 <= len(normalized) <= 11):
        flash('Số điện thoại phải có 10-11 chữ số.', 'error')
        return redirect(url_for('site.home') + '#offer-subscribe')

    current_user = get_current_user()
    user_id = getattr(current_user, 'id', None) if current_user else None

    db_session = get_db_session()
    try:
        # Idempotent insert by unique phone
        db_session.execute(
            text(
                """
                INSERT INTO offer_subscriptions (user_id, phone)
                VALUES (:user_id, :phone)
                ON DUPLICATE KEY UPDATE user_id = VALUES(user_id)
                """
            ),
            {'user_id': str(user_id) if user_id is not None else None, 'phone': normalized},
        )

        # Remember phone for showing points/offers on homepage
        session['offer_phone'] = normalized

        # Ensure loyalty account exists
        LoyaltyService.ensure_account(db_session, normalized, user_id=str(user_id) if user_id is not None else None)

        db_session.commit()
        flash('Đã đăng ký nhận ưu đãi thành công!', 'success')
    except Exception as e:
        db_session.rollback()
        flash('Không thể đăng ký nhận ưu đãi lúc này. Vui lòng thử lại.', 'error')
    finally:
        db_session.close()

    return redirect(url_for('site.home') + '#offer-subscribe')

@site_bp.route('/c/<slug>')
def category(slug):
    """Category listing with filtering and pagination"""
    db_session = get_db_session()
    try:
        category_repo = CategoryRepository(db_session)
        product_repo = ProductRepository(db_session)
        pricing_service = PricingService()
        
        category = category_repo.get_by_slug(slug)
        if not category:
            flash('Danh mục không tồn tại', 'error')
            return redirect(url_for('site.home'))
        
        # Get query parameters
        q = request.args.get('q', '')
        price_min = request.args.get('price_min', type=int)
        price_max = request.args.get('price_max', type=int)
        sort = request.args.get('sort', 'newest')
        page = request.args.get('page', 1, type=int)
        page_size = 24
        
        # Get products with filters
        products, total = product_repo.get_by_category_with_filters(
            category_id=category.id,
            search_term=q,
            price_min=price_min,
            price_max=price_max,
            sort_by=sort,
            page=page,
            per_page=page_size
        )
        
        # Add pricing info
        for product in products:
            effective_price = pricing_service.get_effective_price(product.id)
            product.price = effective_price
            if pricing_service.is_on_sale(product.id):
                product.original_price = float(product.price_original) if hasattr(product, 'price_original') else float(product.price)
            else:
                product.original_price = effective_price
        
        return render_template('site/category.html',
                             category=category,
                             items=products,
                             total=total,
                             page=page,
                             page_size=page_size,
                             q=q,
                             price_min=price_min,
                             price_max=price_max,
                             sort=sort)
    finally:
        db_session.close()

@site_bp.route('/products')
def products():
    """All products page with filtering and pagination"""
    db_session = get_db_session()
    try:
        category_repo = CategoryRepository(db_session)
        product_repo = ProductRepository(db_session)
        pricing_service = PricingService()
        
        # Get query parameters
        q = request.args.get('q', '').strip().lower()  # Strip whitespace and lowercase for matching
        category_id = request.args.get('category', type=int)
        price_min = request.args.get('price_min', type=int)
        price_max = request.args.get('price_max', type=int)
        sort = request.args.get('sort', 'newest')
        page = request.args.get('page', 1, type=int)
        page_size = 24
        
        # Get products with filters - convert empty string to None
        products, total = product_repo.get_all_with_filters(
            search_term=q if q and q.strip() else None,
            category_id=category_id,
            price_min=price_min,
            price_max=price_max,
            sort_by=sort,
            page=page,
            per_page=page_size
        )
        
        # Add pricing info
        for product in products:
            effective_price = pricing_service.get_effective_price(product.id)
            product.price = effective_price
            if pricing_service.is_on_sale(product.id):
                product.original_price = float(product.price_original) if hasattr(product, 'price_original') else float(product.price)
            else:
                product.original_price = effective_price
        
        # Get all categories for filter
        categories = category_repo.get_all_active()
        
        # Get selected category for display
        selected_category = None
        if category_id:
            selected_category = category_repo.get_by_id(category_id)
        
        return render_template('site/products.html',
                             items=products,
                             total=total,
                             page=page,
                             page_size=page_size,
                             q=q,
                             categories=categories,
                             selected_category=selected_category,
                             category_id=category_id,
                             price_min=price_min,
                             price_max=price_max,
                             sort=sort)
    finally:
        db_session.close()

@site_bp.route('/p/<slug>')
def product_detail(slug):
    """Product detail page"""
    db_session = get_db_session()
    try:
        product_repo = ProductRepository(db_session)
        review_repo = ReviewRepository(db_session)
        pricing_service = PricingService()
        stock_service = StockService()
        
        product = product_repo.get_by_slug(slug)
        if not product:
            flash('Sản phẩm không tồn tại', 'error')
            return redirect(url_for('site.home'))
        
        # Get pricing info (don't modify the product object directly)
        effective_price = pricing_service.get_effective_price(product.id)
        is_on_sale = pricing_service.is_on_sale(product.id)
        original_price = float(product.price)
        
        # Debug logging
        import sys
        print(f"[DEBUG] Product: {product.name}", file=sys.stderr)
        print(f"[DEBUG] Price: {product.price}, Type: {type(product.price)}", file=sys.stderr)
        print(f"[DEBUG] Sale Price: {product.sale_price}", file=sys.stderr)
        print(f"[DEBUG] Effective Price: {effective_price}, Type: {type(effective_price)}", file=sys.stderr)
        print(f"[DEBUG] Original Price: {original_price}", file=sys.stderr)
        
        # Get stock info
        stock_info = stock_service.get_stock_info(product.id)
        stock_data = {
            'in_stock': stock_info['in_stock'],
            'qty': stock_info.get('qty_on_hand')
        }
        
        # Get product variants (if table exists)
        variants = []
        try:
            from app.models.product import ProductVariant
            variants = db_session.query(ProductVariant)\
                .filter(ProductVariant.product_id == product.id, ProductVariant.is_active == True)\
                .order_by(ProductVariant.sort_order).all()
        except Exception:
            # Table might not exist yet - ignore
            pass
        
        # Get latest stock movement info (origin and import date)
        stock_origin_info = None
        try:
            from app.models.stock_movement import StockMovement
            latest_stock_in = db_session.query(StockMovement)\
                .filter(StockMovement.product_id == product.id, StockMovement.movement_type == 'in')\
                .order_by(StockMovement.created_at.desc()).first()
            
            if latest_stock_in:
                stock_origin_info = {
                    'origin_country': latest_stock_in.origin_country,
                    'import_date': latest_stock_in.created_at,
                    'supplier': latest_stock_in.supplier.name if latest_stock_in.supplier else None
                }
        except Exception:
            # Table might not exist yet - ignore
            pass
        
        # Get reviews with pagination
        page = request.args.get('page', 1, type=int)
        reviews_list, reviews_total = review_repo.get_product_reviews(
            product_id=product.id,
            page=page,
            per_page=10
        )
        
        # Create reviews data object for template compatibility
        class ReviewsData:
            def __init__(self, items, total):
                self.items = items
                self.total = total
        
        reviews_data = ReviewsData(reviews_list, reviews_total)
        
        # Get random products for recommendation (exclude current product)
        random_products_raw = product_repo.get_random_products(limit=10, exclude_id=product.id)
        
        # Prepare random products with pricing info
        random_products = []
        for random_product in random_products_raw:
            random_effective_price = pricing_service.get_effective_price(random_product.id)
            product_data = {
                'id': random_product.id,
                'name': random_product.name,
                'slug': random_product.slug,
                'image_url': random_product.image_url,
                'price': float(random_product.price),
                'sale_price': float(random_product.sale_price) if random_product.sale_price else None,
                'effective_price': random_effective_price
            }
            random_products.append(product_data)
        
        # Create review form
        review_form = ReviewForm()
        
        return render_template('site/product_detail.html',
                             product=product,
                             effective_price=effective_price,
                             original_price=original_price,
                             stock_data=stock_data,
                             variants=variants,
                             stock_origin_info=stock_origin_info,
                             reviews=reviews_data,
                             review_form=review_form,
                             random_products=random_products)
    finally:
        db_session.close()

@site_bp.route('/p/<slug>/reviews', methods=['POST'])
def submit_review(slug):
    """Submit product review"""
    # Check if user is logged in
    current_user = get_current_user()
    if not current_user:
        flash('Bạn cần đăng nhập để có thể đánh giá sản phẩm', 'error')
        return redirect(url_for('site.login', next=request.url))
    
    db_session = get_db_session()
    try:
        product_repo = ProductRepository(db_session)
        review_repo = ReviewRepository(db_session)
        review_service = ReviewService()
        
        product = product_repo.get_by_slug(slug)
        if not product:
            flash('Sản phẩm không tồn tại', 'error')
            return redirect(url_for('site.home'))
        
        form = ReviewForm()
        if form.validate_on_submit():
            try:
                # Use logged in user's display name or form data
                user_name = form.user_name.data if form.user_name.data else current_user.display_name
                
                # Use the repo instance with session directly
                review = review_repo.create_review(
                    product_id=product.id,
                    user_name=user_name,
                    rating=form.rating.data,
                    content=form.content.data
                )
                db_session.commit()
                flash('Đánh giá của bạn đã được gửi thành công!', 'success')
            except Exception as e:
                db_session.rollback()
                flash('Có lỗi xảy ra khi gửi đánh giá. Vui lòng thử lại.', 'error')
                print(f"Review submission error: {e}")  # For debugging
        else:
            # Display validation errors
            for field, errors in form.errors.items():
                for error in errors:
                    flash(f'{error}', 'error')
        
        return redirect(url_for('site.product_detail', slug=slug) + '#reviews')
    finally:
        db_session.close()

@site_bp.route('/cart')
def cart():
    """Shopping cart page"""
    items, subtotal = get_cart_from_session()
    return render_template('site/cart.html',
                         items=items,
                         subtotal=subtotal)

@site_bp.route('/cart/add', methods=['POST'])
def add_to_cart():
    """Add product to cart"""
    product_id = request.json.get('product_id')
    qty = request.json.get('qty', 1)
    
    if not product_id:
        return jsonify({'success': False, 'message': 'Thiếu thông tin sản phẩm'})
    
    # Validate product exists and in stock
    db_session = get_db_session()
    try:
        product_repo = ProductRepository(db_session)
        stock_service = StockService()
        
        product = product_repo.get_by_id(product_id)
        if not product:
            return jsonify({'success': False, 'message': 'Sản phẩm không tồn tại'})
        
        stock_info = stock_service.get_stock_info(product_id)
        if not stock_info['in_stock']:
            return jsonify({'success': False, 'message': 'Sản phẩm đã hết hàng'})
        
        # Add to session cart
        cart = session.get('cart', {})
        product_id_str = str(product_id)
        cart[product_id_str] = cart.get(product_id_str, 0) + qty
        session['cart'] = cart
        
        return jsonify({
            'success': True,
            'message': 'Đã thêm vào giỏ hàng',
            'cart_count': get_cart_count()
        })
    finally:
        db_session.close()

@site_bp.route('/cart/update', methods=['POST'])
def update_cart():
    """Update cart quantities"""
    updates = request.json.get('updates', {})
    
    cart = session.get('cart', {})
    for product_id, qty in updates.items():
        if qty <= 0:
            cart.pop(product_id, None)
        else:
            cart[product_id] = qty
    
    session['cart'] = cart
    
    items, subtotal = get_cart_from_session()
    return jsonify({
        'success': True,
        'subtotal': subtotal,
        'cart_count': get_cart_count()
    })

@site_bp.route('/checkout', methods=['GET', 'POST'])
def checkout():
    """Checkout page"""
    # Require user to be logged in for checkout
    if 'user_id' not in session:
        flash('Vui lòng đăng nhập để tiến hành đặt hàng', 'warning')
        return redirect(url_for('site.login'))
    
    items, subtotal = get_cart_from_session()
    if not items:
        flash('Giỏ hàng trống', 'error')
        return redirect(url_for('site.cart'))
    
    form = CheckoutForm()

    available_coupons = []
    coupon_error = None
    discount_preview = 0
    
    # Auto-fill user information if logged in and form not submitted
    if request.method == 'GET' and 'user_id' in session:
        db_session = get_db_session()
        try:
            user = db_session.query(User).filter_by(id=session['user_id']).first()
            if user:
                # Pre-fill form with user's information
                form.customer_name.data = user.full_name or ''
                form.phone.data = user.phone or ''

                # Loyalty coupon preview (returning customer + points)
                if user.phone:
                    available_coupons = LoyaltyService.get_available_coupons(
                        db_session,
                        user_id=session.get('user_id'),
                        phone=user.phone,
                        subtotal_vnd=int(subtotal),
                    )
                    if available_coupons:
                        # Pre-fill best available coupon code
                        form.coupon_code.data = available_coupons[0]['code']
                        discount_preview = int(available_coupons[0].get('discount_preview_vnd') or 0)
        except Exception as e:
            pass  # Continue without pre-filling if there's an error
        finally:
            db_session.close()
    
    if form.validate_on_submit():
        try:
            order_service = OrderService()
            
            # No shipping calculation needed
            shipping_fee = 0
            
            # Create order payload with correct structure
            order_payload = {
                'user_id': session['user_id'],  # Add current user's ID
                'customer': {
                    'name': form.customer_name.data,
                    'phone': form.phone.data,
                    'address': form.address.data,
                    'province': form.province.data,
                    'district': form.district.data,
                    'ward': form.ward.data
                },
                'payment_method': form.payment_method.data,
                'discount_code': (form.coupon_code.data or '').strip() or None,
                'items': [{'product_id': item['product_id'], 'qty': item['qty']} for item in items]
            }
            
            order_response = order_service.create_order(order_payload)
            order_code = order_response['order_code']
            
            # Clear cart
            session.pop('cart', None)
            
            # Handle MoMo payment - redirect to MoMo gateway
            if form.payment_method.data == 'MOMO':
                grand_total = order_response['amounts']['grand_total']
                momo_result = MoMoService.create_payment_request(
                    order_id=order_code,
                    amount=int(grand_total),
                    order_info=f'Thanh toán đơn hàng {order_code}'
                )
                
                if momo_result['success']:
                    # Save momo_request_id to order
                    db_session = get_db_session()
                    try:
                        order = db_session.query(Order).filter_by(order_code=order_code).first()
                        if order:
                            order.momo_request_id = momo_result['request_id']
                            db_session.commit()
                    finally:
                        db_session.close()
                    
                    # Redirect to MoMo payment page
                    return redirect(momo_result['pay_url'])
                else:
                    flash(f'Lỗi kết nối MoMo: {momo_result["error"]}', 'error')
                    return redirect(url_for('site.order_detail', order_code=order_code))
            
            flash('Đặt hàng thành công!', 'success')
            return redirect(url_for('site.order_detail', order_code=order_code))
            
        except Exception as e:
            # Log the actual error for debugging
            print(f"Error creating order: {str(e)}")
            import traceback
            traceback.print_exc()
            
            error_msg = str(e).lower()
            # More specific error messages
            if "stock" in error_msg or "insufficient" in error_msg:
                flash('Một số sản phẩm trong giỏ hàng đã hết hàng.', 'error')
            elif "product" in error_msg and "not found" in error_msg:
                flash('Có sản phẩm không tồn tại trong giỏ hàng.', 'error')
            else:
                flash(f'Có lỗi xảy ra khi đặt hàng: {str(e)}', 'error')

            # Recompute coupon preview for re-render
            db_session = get_db_session()
            try:
                available_coupons = LoyaltyService.get_available_coupons(
                    db_session,
                    user_id=session.get('user_id'),
                    phone=form.phone.data,
                    subtotal_vnd=int(subtotal),
                )
                try:
                    _, discount_preview = LoyaltyService.calculate_discount_for_code(
                        db_session,
                        user_id=session.get('user_id'),
                        phone=form.phone.data,
                        subtotal_vnd=int(subtotal),
                        code=form.coupon_code.data,
                    )
                except Exception:
                    discount_preview = 0
            finally:
                db_session.close()
    
    # No shipping fee calculation needed
    shipping_fee = 0
    
    return render_template('site/checkout.html',
                         form=form,
                         items=items,
                         subtotal=subtotal,
                         shipping_fee=shipping_fee,
                         discount_amount=discount_preview,
                         available_coupons=available_coupons,
                         grand_total=max(0, subtotal + shipping_fee - discount_preview))


@site_bp.route('/checkout/preview-discount', methods=['POST'])
@csrf.exempt
def preview_checkout_discount():
    """Preview coupon discount and grand total on checkout page"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Vui lòng đăng nhập để áp mã ưu đãi.'}), 401

    items, subtotal = get_cart_from_session()
    if not items:
        return jsonify({'success': False, 'message': 'Giỏ hàng trống.'}), 400

    data = request.get_json(silent=True) or {}
    coupon_code = (data.get('coupon_code') or '').strip()
    phone = (data.get('phone') or '').strip()

    if not coupon_code:
        return jsonify({'success': False, 'message': 'Vui lòng nhập mã ưu đãi.'}), 400

    if not phone:
        return jsonify({'success': False, 'message': 'Vui lòng nhập số điện thoại để áp mã.'}), 400

    db_session = get_db_session()
    try:
        normalized_code, discount_amount = LoyaltyService.calculate_discount_for_code(
            db_session,
            user_id=session.get('user_id'),
            phone=phone,
            subtotal_vnd=int(subtotal),
            code=coupon_code,
        )
        grand_total = max(0, int(subtotal) - int(discount_amount))

        return jsonify({
            'success': True,
            'discount_code': normalized_code,
            'subtotal': int(subtotal),
            'discount_amount': int(discount_amount),
            'grand_total': int(grand_total),
        })
    except ValueError as e:
        return jsonify({'success': False, 'message': str(e)}), 400
    except Exception:
        return jsonify({'success': False, 'message': 'Không thể kiểm tra mã ưu đãi lúc này.'}), 500
    finally:
        db_session.close()


@site_bp.route('/api/calculate-shipping', methods=['POST'])
@csrf.exempt
def api_calculate_shipping():
    """API endpoint to calculate shipping fee - DISABLED"""
    try:
        data = request.get_json()
        
        return jsonify({
            'success': True,
            'shipping_fee': 0,
            'is_free': True,
            'available_methods': [],
            'selected_rate': None
        })
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e),
            'shipping_fee': 0  # No shipping fee
        }), 400

@site_bp.route('/orders/<order_code>')
def order_detail(order_code):
    """Order detail page"""
    # Require user to be logged in
    if 'user_id' not in session:
        flash('Vui lòng đăng nhập để xem chi tiết đơn hàng', 'warning')
        return redirect(url_for('site.login'))
    
    db_session = get_db_session()
    try:
        order_repo = OrderRepository(db_session)
        order_service = OrderService()
        review_service = ReviewService()
        
        order = order_repo.get_by_code(order_code)
        if not order:
            flash('Đơn hàng không tồn tại', 'error')
            return redirect(url_for('site.home'))
        
        # Check if order belongs to current user - fix type mismatch
        current_user_id = session.get('user_id')
        if order.user_id and str(order.user_id) != str(current_user_id):
            flash('Bạn không có quyền truy cập đơn hàng này', 'error')
            return redirect(url_for('site.home'))
        
        # Get review status for order items
        review_status = {}
        can_review = order.status in ['fulfilled', 'completed']
        if can_review:
            review_status = review_service.get_order_item_review_status(order.id)
        
        # Get order timeline from events relationship
        timeline = order.events  # Order events are already ordered by created_at desc

        # Loyalty info: show points balance + points for this order (if any)
        loyalty_points_balance = None
        loyalty_points_for_order = 0
        loyalty_points_awarded = False
        loyalty_points_awarded_value = 0
        loyalty_points_note = None

        try:
            order_phone = getattr(order, 'phone', None) or ''
            if order_phone:
                order_phone_n = ''.join(ch for ch in order_phone if ch.isdigit())
                loyalty_points_balance = LoyaltyService.get_points_balance(db_session, order_phone)

                try:
                    order_amount_vnd = int(float(getattr(order, 'grand_total', 0) or 0))
                except Exception:
                    order_amount_vnd = 0

                loyalty_points_for_order = LoyaltyService.points_from_amount_vnd(order_amount_vnd)

                if loyalty_points_for_order > 0 and getattr(order, 'order_code', None):
                    loyalty_points_awarded = LoyaltyService.has_order_points_transaction(db_session, order_phone, order.order_code)
                    if loyalty_points_awarded:
                        row = db_session.execute(
                            text(
                                """
                                SELECT points_delta
                                FROM loyalty_transactions
                                WHERE phone = :phone
                                  AND order_code = :order_code
                                  AND reason = 'order_paid'
                                ORDER BY id DESC
                                LIMIT 1
                                """
                            ),
                            {'phone': order_phone_n, 'order_code': order.order_code},
                        ).fetchone()
                        loyalty_points_awarded_value = int(row[0] or 0) if row else int(loyalty_points_for_order)

                # Friendly note about when points are applied
                payment_method = str(getattr(order, 'payment_method', '') or '')
                payment_status = str(getattr(order, 'payment_status', '') or '')
                status = str(getattr(order, 'status', '') or '')

                if payment_method.upper() == 'MOMO':
                    if payment_status == 'paid':
                        loyalty_points_note = 'Điểm thường được cộng ngay sau khi thanh toán MoMo thành công.'
                    else:
                        loyalty_points_note = 'Điểm sẽ được cộng sau khi thanh toán MoMo thành công.'
                else:
                    if status == 'completed' or payment_status == 'paid':
                        loyalty_points_note = 'Điểm sẽ được cộng khi đơn hàng được xác nhận hoàn tất.'
                    else:
                        loyalty_points_note = 'Điểm sẽ được cộng sau khi đơn hàng hoàn tất (bạn xác nhận đã nhận hàng).'
        except Exception:
            loyalty_points_balance = None
            loyalty_points_for_order = 0
            loyalty_points_awarded = False
            loyalty_points_awarded_value = 0
            loyalty_points_note = None
        
        payment_status = str(getattr(order, 'payment_status', '') or '')
        order_status = str(getattr(order, 'status', '') or '')
        delivery_eta_min = None
        delivery_eta_max = None

        if order_status != 'cancelled' and payment_status in ['paid', 'momo_paid'] and getattr(order, 'created_at', None):
            delivery_eta_min = order.created_at + timedelta(days=1)
            delivery_eta_max = order.created_at + timedelta(days=5)

        return render_template(
            'site/order_detail.html',
            order=order,
            timeline=timeline,
            loyalty_points_balance=loyalty_points_balance,
            loyalty_points_for_order=loyalty_points_for_order,
            loyalty_points_awarded=loyalty_points_awarded,
            loyalty_points_awarded_value=loyalty_points_awarded_value,
            loyalty_points_note=loyalty_points_note,
            delivery_eta_min=delivery_eta_min,
            delivery_eta_max=delivery_eta_max,
            review_status=review_status,
            can_review=can_review,
        )
    finally:
        db_session.close()


@site_bp.route('/orders/<order_code>/review', methods=['POST'])
def submit_order_review(order_code):
    """Submit a review for a product in an order"""
    # Require user to be logged in
    if 'user_id' not in session:
        flash('Vui lòng đăng nhập để đánh giá sản phẩm', 'warning')
        return redirect(url_for('site.login'))
    
    db_session = get_db_session()
    try:
        order_repo = OrderRepository(db_session)
        review_service = ReviewService()
        
        order = order_repo.get_by_code(order_code)
        if not order:
            flash('Đơn hàng không tồn tại', 'error')
            return redirect(url_for('site.home'))
        
        # Check if order belongs to current user
        current_user_id = session.get('user_id')
        if order.user_id and str(order.user_id) != str(current_user_id):
            flash('Bạn không có quyền truy cập đơn hàng này', 'error')
            return redirect(url_for('site.home'))
        
        # Check if order is completed/fulfilled
        if order.status not in ['fulfilled', 'completed']:
            flash('Chỉ có thể đánh giá đơn hàng đã hoàn thành', 'warning')
            return redirect(url_for('site.order_detail', order_code=order_code))
        
        # Get form data
        product_id = request.form.get('product_id', type=int)
        rating = request.form.get('rating', type=int)
        content = request.form.get('content', '').strip()
        
        if not product_id or not rating:
            flash('Vui lòng chọn sản phẩm và đánh giá sao', 'error')
            return redirect(url_for('site.order_detail', order_code=order_code))
        
        # Verify product is in the order
        product_in_order = False
        for item in order.items:
            if item.product_id == product_id:
                product_in_order = True
                break
        
        if not product_in_order:
            flash('Sản phẩm không có trong đơn hàng này', 'error')
            return redirect(url_for('site.order_detail', order_code=order_code))
        
        # Create review
        try:
            review_service.create_order_review(
                order_id=order.id,
                product_id=product_id,
                user_name=order.customer_name,
                rating=rating,
                content=content
            )
            flash('Cảm ơn bạn đã đánh giá sản phẩm!', 'success')
        except ValueError as e:
            flash(str(e), 'warning')
        except Exception as e:
            flash('Có lỗi xảy ra khi gửi đánh giá', 'error')
            print(f"Review error: {e}")
        
        return redirect(url_for('site.order_detail', order_code=order_code))
    finally:
        db_session.close()


@site_bp.route('/my-orders')
def my_orders():
    """My orders page - show all orders"""
    # Require user to be logged in
    if 'user_id' not in session:
        flash('Vui lòng đăng nhập để xem đơn hàng', 'warning')
        return redirect(url_for('site.login'))
    
    status = request.args.get('status', 'all')
    page = int(request.args.get('page', 1))
    per_page = 10
    
    db_session = get_db_session()
    try:
        order_repo = OrderRepository(db_session)
        current_user_id = session['user_id']
        
        # Get status counts for tabs
        status_counts = order_repo.count_orders_by_status_for_user(current_user_id)
        
        if status == 'all':
            orders, total = order_repo.search_orders(None, '', page, per_page, current_user_id)
        else:
            orders, total = order_repo.get_orders_by_status(status, page, per_page, current_user_id)
        
        # Calculate pagination
        total_pages = (total + per_page - 1) // per_page
        
        return render_template('site/my_orders.html',
                             orders=orders,
                             current_status=status,
                             page=page,
                             total_pages=total_pages,
                             total=total,
                             status_counts=status_counts)
    finally:
        db_session.close()


@site_bp.route('/orders/<order_code>/cancel', methods=['POST'])
@csrf.exempt
def cancel_order_view(order_code):
    """Cancel order from frontend"""
    
    # Require user to be logged in
    if 'user_id' not in session:
        flash('Vui lòng đăng nhập để hủy đơn hàng', 'warning')
        return redirect(url_for('site.login'))
    
    db_session = get_db_session()
    try:
        order_repo = OrderRepository(db_session)
        order_service = OrderService()
        
        # Get cancellation note from form if provided
        note = request.form.get('note', 'Khách hàng yêu cầu hủy đơn hàng')
        
        order = order_repo.get_by_code(order_code)
        if not order:
            flash('Đơn hàng không tồn tại', 'error')
            return redirect(url_for('site.my_orders'))
        
        # Check if order belongs to current user - fix type mismatch
        current_user_id = session.get('user_id')
        if order.user_id and str(order.user_id) != str(current_user_id):
            flash('Bạn không có quyền hủy đơn hàng này', 'error')
            return redirect(url_for('site.my_orders'))
        
        # Only allow cancellation for pending and confirmed orders
        if order.status not in ['pending', 'confirmed']:
            flash(f'Không thể hủy đơn hàng ở trạng thái: {order.status}', 'error')
            return redirect(url_for('site.order_detail', order_code=order_code))
        
        # Cancel the order using service
        order_service.cancel_order(order_code, note)
        
        flash('Đơn hàng đã được hủy thành công!', 'success')
        return redirect(url_for('site.order_detail', order_code=order_code))
        
    except Exception as e:
        flash(f'Có lỗi xảy ra khi hủy đơn hàng: {str(e)}', 'error')
        return redirect(url_for('site.order_detail', order_code=order_code))
    finally:
        db_session.close()

@site_bp.route('/momo/return')
def momo_return():
    """MoMo return URL - user redirect after payment"""
    order_code = request.args.get('orderId')
    result_code = request.args.get('resultCode')
    
    if not order_code:
        flash('Không tìm thấy thông tin đơn hàng', 'error')
        return redirect(url_for('site.home'))

    # IMPORTANT:
    # The redirectUrl (/momo/return) is not a reliable source of truth.
    # MoMo's IPN (/momo/ipn) should update the order. As a fallback (e.g. localhost
    # can't receive IPN), we query MoMo server-side to confirm and then update.
    db_session = get_db_session()
    try:
        order = db_session.query(Order).filter_by(order_code=order_code).first()
        if not order:
            flash('Không tìm thấy đơn hàng trong hệ thống', 'error')
            return redirect(url_for('site.home'))

        if result_code and MoMoService.is_payment_successful(result_code):
            # If IPN already processed, just show success.
            if order.payment_status == 'paid' and order.status != 'pending_payment':
                flash('Thanh toán MoMo thành công!', 'success')
            else:
                # Fallback verify by querying MoMo
                request_id = order.momo_request_id or request.args.get('requestId')
                query_result = None
                if request_id:
                    query_result = MoMoService.query_transaction_status(order_code, request_id)

                if query_result and query_result.get('success') and MoMoService.is_payment_successful(query_result.get('result_code')):
                    trans_id = query_result.get('trans_id') or request.args.get('transId')

                    order.payment_status = 'paid'
                    if trans_id:
                        order.momo_trans_id = str(trans_id)
                    if order.status == 'pending_payment':
                        order.status = 'waiting_admin_confirmation'

                    # Avoid duplicate momo_paid events
                    from app.models.order import OrderEvent
                    existing_event = db_session.query(OrderEvent).filter_by(order_id=order.id, event_type='momo_paid').first()
                    if not existing_event:
                        from app.repositories.order_repo import OrderRepository
                        order_repo = OrderRepository(db_session)
                        note = f"MoMo payment successful. Trans ID: {trans_id}" if trans_id else "MoMo payment successful."
                        order_repo.add_event(order.id, 'momo_paid', note)

                    db_session.commit()

                    # Loyalty: award points + update preferred categories (idempotent)
                    try:
                        order_amount = int(getattr(order, 'grand_total', 0) or 0)
                        order_phone = getattr(order, 'phone', None) or (current_user.phone if current_user else None)
                        if order_phone:
                            LoyaltyService.award_points_for_paid_order(
                                db_session,
                                order_code=order.order_code,
                                phone=order_phone,
                                amount_vnd=order_amount,
                                user_id=str(getattr(current_user, 'id', None)) if current_user else None,
                            )
                            LoyaltyService.update_category_stats_for_order(db_session, order_code=order.order_code, phone=order_phone)
                            db_session.commit()
                    except Exception:
                        db_session.rollback()

                    flash('Thanh toán MoMo thành công!', 'success')
                else:
                    # Payment may still be processing or IPN may arrive later.
                    flash('Đã quay lại từ MoMo nhưng hệ thống chưa xác nhận được giao dịch. Vui lòng chờ 1-2 phút và tải lại trang đơn hàng.', 'warning')
        else:
            flash('Thanh toán chưa thành công. Vui lòng thử lại.', 'warning')
    finally:
        db_session.close()

    return redirect(url_for('site.order_detail', order_code=order_code))


@site_bp.route('/momo/ipn', methods=['POST'])
@csrf.exempt
def momo_ipn():
    """MoMo IPN callback - server to server"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'message': 'Invalid data'}), 400
        
        # Verify signature
        if not MoMoService.verify_ipn_signature(data):
            print("MoMo IPN: Invalid signature")
            return jsonify({'message': 'Invalid signature'}), 400
        
        order_code = data.get('orderId')
        result_code = data.get('resultCode')
        trans_id = data.get('transId')
        
        print(f"MoMo IPN received: order={order_code}, resultCode={result_code}, transId={trans_id}")
        
        if MoMoService.is_payment_successful(result_code):
            # Update order payment status
            db_session = get_db_session()
            try:
                order = db_session.query(Order).filter_by(order_code=order_code).first()
                if order:
                    changed = False

                    if order.payment_status != 'paid':
                        order.payment_status = 'paid'
                        changed = True

                    if trans_id and order.momo_trans_id != str(trans_id):
                        order.momo_trans_id = str(trans_id)
                        changed = True

                    if order.status == 'pending_payment':
                        order.status = 'waiting_admin_confirmation'
                        changed = True

                    # Add payment event (idempotent)
                    from app.models.order import OrderEvent
                    existing_event = db_session.query(OrderEvent).filter_by(order_id=order.id, event_type='momo_paid').first()
                    if not existing_event:
                        from app.repositories.order_repo import OrderRepository
                        order_repo = OrderRepository(db_session)
                        order_repo.add_event(order.id, 'momo_paid', f"MoMo payment successful. Trans ID: {trans_id}")
                        changed = True

                    if changed:
                        db_session.commit()
                        print(f"Order {order_code} updated by IPN")

                    # Loyalty: award points + update preferred categories (idempotent)
                    try:
                        order_amount = int(getattr(order, 'grand_total', 0) or 0)
                        order_phone = getattr(order, 'phone', None)
                        if order_phone:
                            LoyaltyService.award_points_for_paid_order(
                                db_session,
                                order_code=order.order_code,
                                phone=order_phone,
                                amount_vnd=order_amount,
                                user_id=str(getattr(order, 'user_id', None)) if getattr(order, 'user_id', None) else None,
                            )
                            LoyaltyService.update_category_stats_for_order(db_session, order_code=order.order_code, phone=order_phone)
                            db_session.commit()
                    except Exception:
                        db_session.rollback()
            except Exception as e:
                print(f"Error updating order: {e}")
                db_session.rollback()
            finally:
                db_session.close()
        
        return jsonify({'message': 'Success'}), 200
        
    except Exception as e:
        print(f"MoMo IPN error: {e}")
        return jsonify({'message': 'Internal error'}), 500


# Authentication routes
@site_bp.route('/login', methods=['GET', 'POST'])
def login():
    """Login page"""
    form = LoginForm()
    
    if form.validate_on_submit():
        db_session = get_db_session()
        try:
            user = db_session.query(User).filter_by(username=form.username.data).first()
            
            if user and check_password(form.password.data, user.password_hash):
                if not user.is_active:
                    flash('Tài khoản đã bị vô hiệu hóa', 'error')
                    return render_template('site/login.html', form=form)
                
                # Update last login
                user.update_last_login()
                db_session.commit()
                
                # Store user in session
                session['user_id'] = user.id
                session['user_email'] = user.email
                session['user_name'] = user.display_name
                
                if form.remember_me.data:
                    session.permanent = True
                
                flash(f'Chào mừng {user.full_name}!', 'success')
                
                # Redirect to appropriate page based on user role
                next_page = request.args.get('next')
                if next_page:
                    return redirect(next_page)
                elif user.is_admin():
                    return redirect(url_for('admin.dashboard'))
                else:
                    return redirect(url_for('site.home'))
            else:
                flash('Tên đăng nhập hoặc mật khẩu không đúng', 'error')
                
        except Exception as e:
            flash('Có lỗi xảy ra khi đăng nhập', 'error')
        finally:
            db_session.close()
    
    return render_template('site/login.html', form=form)


@site_bp.route('/register', methods=['GET', 'POST'])
def register():
    """Registration page"""
    form = RegisterForm()
    
    if form.validate_on_submit():
        db_session = get_db_session()
        try:
            # Create new user
            user = User(
                username=form.username.data,
                email=form.email.data,
                password_hash=hash_password(form.password.data),
                full_name=form.full_name.data or None,
                phone=form.phone.data or None,
                is_active=True,
                email_verified=False
            )
            
            db_session.add(user)
            db_session.commit()
            
            flash('Đăng ký thành công! Bạn có thể đăng nhập ngay bây giờ.', 'success')
            return redirect(url_for('site.login'))
            
        except Exception as e:
            db_session.rollback()
            flash('Có lỗi xảy ra khi đăng ký. Vui lòng thử lại.', 'error')
        finally:
            db_session.close()
    
    return render_template('site/register.html', form=form)


@site_bp.route('/logout')
def logout():
    """Logout user"""
    user_name = session.get('user_name', 'Bạn')

    session.clear()
    flash(f'Tạm biệt {user_name}!', 'info')
    return redirect(url_for('site.home'))


@site_bp.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    """Forgot password page - Request password reset"""
    form = ForgotPasswordForm()
    
    if form.validate_on_submit():
        db_session = get_db_session()
        try:
            user = db_session.query(User).filter_by(username=form.username.data).first()
            
            if user:
                # Store username in session for password reset
                session['reset_username'] = user.username
                session['reset_user_id'] = user.id
                flash('Tìm thấy tài khoản! Vui lòng đặt mật khẩu mới.', 'success')
                return redirect(url_for('site.reset_password'))
            else:
                flash('Tên đăng nhập không tồn tại trong hệ thống.', 'error')
                
        except Exception as e:
            flash('Có lỗi xảy ra. Vui lòng thử lại.', 'error')
        finally:
            db_session.close()
    
    return render_template('site/forgot_password.html', form=form)


@site_bp.route('/reset-password', methods=['GET', 'POST'])
def reset_password():
    """Reset password page - Set new password"""
    # Check if user came from forgot password page
    if 'reset_username' not in session or 'reset_user_id' not in session:
        flash('Vui lòng nhập tên đăng nhập trước.', 'warning')
        return redirect(url_for('site.forgot_password'))
    
    form = ResetPasswordForm()
    
    if form.validate_on_submit():
        db_session = get_db_session()
        try:
            user = db_session.query(User).filter_by(id=session['reset_user_id']).first()
            
            if user:
                # Update password
                user.password_hash = hash_password(form.password.data)
                db_session.commit()
                
                # Clear reset session data
                session.pop('reset_username', None)
                session.pop('reset_user_id', None)
                
                flash('Đặt lại mật khẩu thành công! Vui lòng đăng nhập.', 'success')
                return redirect(url_for('site.login'))
            else:
                flash('Không tìm thấy tài khoản.', 'error')
                return redirect(url_for('site.forgot_password'))
                
        except Exception as e:
            db_session.rollback()
            flash('Có lỗi xảy ra khi đặt lại mật khẩu.', 'error')
        finally:
            db_session.close()
    
    return render_template('site/reset_password.html', form=form, username=session.get('reset_username'))


@site_bp.route('/profile')
def profile():
    """User profile page"""
    if 'user_id' not in session:
        flash('Vui lòng đăng nhập để xem thông tin cá nhân', 'warning')
        return redirect(url_for('site.login'))
    
    db_session = get_db_session()
    try:
        user = db_session.query(User).filter_by(id=session['user_id']).first()
        if not user:
            session.clear()
            flash('Phiên đăng nhập đã hết hạn', 'warning')
            return redirect(url_for('site.login'))

        phone_for_loyalty = (user.phone or '').strip() or session.get('offer_phone')
        loyalty_points = 0
        loyalty_top_categories = []
        loyalty_recent_transactions = []

        if phone_for_loyalty:
            try:
                loyalty_points = LoyaltyService.get_points_balance(db_session, phone_for_loyalty)
                loyalty_top_categories = LoyaltyService.get_top_categories(db_session, phone_for_loyalty, limit=6)
                loyalty_recent_transactions = LoyaltyService.get_recent_transactions(db_session, phone_for_loyalty, limit=8)
            except Exception:
                loyalty_points = 0
                loyalty_top_categories = []
                loyalty_recent_transactions = []

        return render_template(
            'site/profile.html',
            user=user,
            loyalty_phone=phone_for_loyalty,
            loyalty_points=loyalty_points,
            loyalty_top_categories=loyalty_top_categories,
            loyalty_recent_transactions=loyalty_recent_transactions,
        )
    finally:
        db_session.close()


@site_bp.route('/profile/edit', methods=['GET', 'POST'])
def edit_profile():
    """Edit user profile"""
    if 'user_id' not in session:
        flash('Vui lòng đăng nhập để chỉnh sửa thông tin', 'warning')
        return redirect(url_for('site.login'))
    
    db_session = get_db_session()
    try:
        user = db_session.query(User).filter_by(id=session['user_id']).first()
        if not user:
            session.clear()
            flash('Phiên đăng nhập đã hết hạn', 'warning')
            return redirect(url_for('site.login'))
        
        if request.method == 'POST':
            # Get form data
            full_name = request.form.get('full_name', '').strip()
            email = request.form.get('email', '').strip()
            phone = request.form.get('phone', '').strip()
            
            # Validate email uniqueness if provided and changed
            if email and email != user.email:
                existing_email = db_session.query(User).filter(
                    User.email == email,
                    User.id != user.id
                ).first()
                if existing_email:
                    flash('Email này đã được sử dụng bởi tài khoản khác', 'error')
                    return render_template('site/edit_profile.html', user=user)
            
            # Update user info
            user.full_name = full_name if full_name else None
            user.email = email if email else None
            user.phone = phone if phone else None
            
            db_session.commit()
            
            # Update session with new display name
            session['user_name'] = user.display_name
            
            flash('Cập nhật thông tin thành công!', 'success')
            return redirect(url_for('site.profile'))
        
        # GET request - show edit form
        return render_template('site/edit_profile.html', user=user)
        
    except Exception as e:
        db_session.rollback()
        flash(f'Có lỗi xảy ra: {str(e)}', 'error')
        return redirect(url_for('site.profile'))
    finally:
        db_session.close()


@site_bp.route('/change-password', methods=['GET', 'POST'])
def change_password():
    """Change user password"""
    if 'user_id' not in session:
        flash('Vui lòng đăng nhập để tiếp tục', 'error')
        return redirect(url_for('site.login'))
    
    db_session = get_session()
    try:
        user = db_session.query(User).get(session['user_id'])
        if not user:
            flash('Không tìm thấy thông tin người dùng', 'error')
            return redirect(url_for('site.login'))
        
        if request.method == 'POST':
            # Get form data
            current_password = request.form.get('current_password', '').strip()
            new_password = request.form.get('new_password', '').strip()
            confirm_password = request.form.get('confirm_password', '').strip()
            
            # Validate current password
            if not current_password or not check_password(current_password, user.password_hash):
                flash('Mật khẩu hiện tại không đúng', 'error')
                return render_template('site/change_password.html', user=user)
            
            # Validate new password
            if not new_password:
                flash('Mật khẩu mới không được để trống', 'error')
                return render_template('site/change_password.html', user=user)
            
            if len(new_password) < 6:
                flash('Mật khẩu mới phải có ít nhất 6 ký tự', 'error')
                return render_template('site/change_password.html', user=user)
            
            if new_password != confirm_password:
                flash('Xác nhận mật khẩu không khớp', 'error')
                return render_template('site/change_password.html', user=user)
            
            # Update password
            user.password_hash = hash_password(new_password)
            db_session.commit()
            
            flash('Đổi mật khẩu thành công', 'success')
            return redirect(url_for('site.profile'))
        
        # GET request - show change password form
        return render_template('site/change_password.html', user=user)
        
    except Exception as e:
        db_session.rollback()
        flash(f'Có lỗi xảy ra: {str(e)}', 'error')
        return redirect(url_for('site.profile'))
    finally:
        db_session.close()


@site_bp.route('/orders/<order_code>/confirm-transfer', methods=['POST'])
@csrf.exempt
def confirm_transfer(order_code):
    """User confirms bank transfer payment"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 401
    
    try:
        order_service = OrderService()
        result = order_service.confirm_bank_transfer(order_code, session['user_id'])
        return jsonify({'success': True, 'message': 'Đã xác nhận chuyển khoản!', 'order': result})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@site_bp.route('/orders/<order_code>/complete', methods=['POST'])
@csrf.exempt
def complete_order(order_code):
    """User confirms receipt of order"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Unauthorized'}), 401
    
    try:
        order_service = OrderService()
        result = order_service.complete_order(order_code, session['user_id'])
        flash('Cảm ơn bạn đã xác nhận nhận hàng!', 'success')
        return jsonify({'success': True, 'message': 'Đã xác nhận nhận hàng!', 'order': result})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400


@site_bp.route('/user/orders/<order_code>/confirm-received', methods=['POST'])
@csrf.exempt
def confirm_received(order_code):
    """User confirms receipt of order (new endpoint matching JavaScript)"""
    if 'user_id' not in session:
        return jsonify({'success': False, 'error': 'Bạn cần đăng nhập để thực hiện thao tác này'}), 401

    try:
        service = OrderService()
        service.user_confirm_received(order_code, session['user_id'])
        return jsonify({'success': True, 'message': 'Cảm ơn bạn đã xác nhận nhận hàng! Đơn hàng đã hoàn tất.'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400