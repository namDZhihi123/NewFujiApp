"""
Backend Dispatch API for Chatbot
Handles database queries based on AI requests
"""

from flask import Blueprint, request, jsonify, current_app
from sqlalchemy import and_, or_, text
from app.extensions import db
from app.models.product import Product
from app.models.category import Category  
from app.models.order import Order
from app.models.review import ProductReview
from app.repositories.product_repo import ProductRepository
from app.repositories.review_repo import review_repo
import logging
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

backend_bp = Blueprint('backend', __name__, url_prefix='/backend')

class BackendDispatcher:
    """Handles database queries for chatbot requests"""
    
    def __init__(self):
        self.product_repo = ProductRepository()
    
    def search_products(self, params):
        """Search products based on parameters"""
        try:
            query = Product.query.filter(Product.is_active == True)
            
            # Log input params for debugging
            logger.info(f"🔍 SEARCH_PRODUCTS called with params: {params}")
            
            # Text search filter
            if 'query_text' in params and params['query_text']:
                search_text = params['query_text']
                logger.info(f"  - query_text: '{search_text}'")
                
                # Handle special cases for price sorting
                if 'giá cao nhất' in search_text.lower() or 'đắt nhất' in search_text.lower():
                    query = query.order_by(Product.price.desc())
                elif 'giá thấp nhất' in search_text.lower() or 'rẻ nhất' in search_text.lower():
                    query = query.order_by(Product.price.asc())
                else:
                    # Clean search text - remove common prefixes
                    clean_search = search_text.lower().strip()
                    # Remove common fruit prefixes
                    prefixes_to_remove = ['quả ', 'trái ', 'fruit ', 'hoa quả ']
                    for prefix in prefixes_to_remove:
                        if clean_search.startswith(prefix):
                            clean_search = clean_search[len(prefix):].strip()
                            break

                    # For single fruit keyword (e.g. "nho", "táo"), use strict matching
                    # on product name/category to avoid noisy matches from short_desc.
                    fruit_keywords = {
                        'cam', 'cherry', 'chôm chôm', 'dâu tây', 'dưa', 'hồng', 'kiwi',
                        'lê', 'lựu', 'măng cụt', 'mận', 'na', 'nho', 'quýt', 'roi',
                        'sầu riêng', 'thanh long', 'táo', 'việt quất', 'xoài', 'đào'
                    }
                    is_single_keyword = len(clean_search.split()) == 1

                    if is_single_keyword and clean_search in fruit_keywords:
                        query = query.filter(
                            or_(
                                Product.name.ilike(f"%{clean_search}%"),
                                Product.categories.any(Category.name.ilike(f"%{clean_search}%"))
                            )
                        )
                    else:
                        # General text search with both original and cleaned text
                        query = query.filter(
                            or_(
                                Product.name.ilike(f"%{search_text}%"),
                                Product.name.ilike(f"%{clean_search}%"),
                                Product.short_desc.ilike(f"%{search_text}%"),
                                Product.short_desc.ilike(f"%{clean_search}%")
                            )
                        )
            
            # Remove age filters as they don't apply to fruit products
            
            # Category filter
            if 'category' in params and params['category']:
                query = query.join(Product.categories).filter(
                    Category.name.ilike(f"%{params['category']}%")
                )
            
            # Topic/keyword filter
            if 'topic' in params and params['topic']:
                topic = params['topic']
                query = query.filter(
                    or_(
                        Product.name.ilike(f"%{topic}%"),
                        Product.short_desc.ilike(f"%{topic}%")
                    )
                )
            
            # Price filter
            if 'price_min' in params and params['price_min'] is not None:
                logger.info(f"  - price_min: {params['price_min']:,}đ")
                query = query.filter(Product.price >= params['price_min'])
            if 'price_max' in params and params['price_max'] is not None:
                logger.info(f"  - price_max: {params['price_max']:,}đ")
                query = query.filter(Product.price <= params['price_max'])
            
            # Sorting
            if 'sort_by' in params:
                if params['sort_by'] == 'price':
                    if params.get('sort_order', 'asc') == 'desc':
                        query = query.order_by(Product.price.desc())
                    else:
                        query = query.order_by(Product.price.asc())
                elif params['sort_by'] == 'name':
                    if params.get('sort_order', 'asc') == 'desc':
                        query = query.order_by(Product.name.desc())
                    else:
                        query = query.order_by(Product.name.asc())
                elif params['sort_by'] == 'created':
                    if params.get('sort_order', 'asc') == 'desc':
                        query = query.order_by(Product.created_at.desc())
                    else:
                        query = query.order_by(Product.created_at.asc())
            elif 'query_text' not in params or not params.get('query_text'):
                query = query.order_by(Product.name.asc())
            
            # Limit results
            limit = params.get('limit', 10)
            offset = params.get('offset', 0)
            products = query.offset(offset).limit(limit).all()
            
            # If no products found with specific criteria, try broader search
            if not products and (params.get('query_text') or params.get('category') or params.get('topic')):
                logger.warning(f"⚠️ FALLBACK TRIGGERED - Original query found 0 results. Params: {params}")
                logger.info("Retrying with relaxed price filters...")
                
                # Try search without PRICE filter only (keep text/category filter)
                fallback_query = Product.query.filter(Product.is_active == True)
                
                # Always apply text search if provided (don't remove it in fallback)
                if params.get('query_text'):
                    search_text = str(params['query_text']).strip()
                    clean_search = search_text.lower().strip()
                    fruit_keywords = {
                        'cam', 'cherry', 'chôm chôm', 'dâu tây', 'dưa', 'hồng', 'kiwi',
                        'lê', 'lựu', 'măng cụt', 'mận', 'na', 'nho', 'quýt', 'roi',
                        'sầu riêng', 'thanh long', 'táo', 'việt quất', 'xoài', 'đào'
                    }
                    is_single_keyword = len(clean_search.split()) == 1

                    if is_single_keyword and clean_search in fruit_keywords:
                        fallback_query = fallback_query.filter(
                            or_(
                                Product.name.ilike(f"%{clean_search}%"),
                                Product.categories.any(Category.name.ilike(f"%{clean_search}%"))
                            )
                        )
                    else:
                        fallback_query = fallback_query.filter(
                            or_(
                                Product.name.ilike(f"%{search_text}%"),
                                Product.short_desc.ilike(f"%{search_text}%")
                            )
                        )
                
                # Always apply category filter if provided
                if params.get('category'):
                    fallback_query = fallback_query.join(Product.categories).filter(
                        Category.name.ilike(f"%{params['category']}%")
                    )
                
                # Always apply topic filter if provided
                if params.get('topic'):
                    topic = params['topic']
                    fallback_query = fallback_query.filter(
                        or_(
                            Product.name.ilike(f"%{topic}%"),
                            Product.short_desc.ilike(f"%{topic}%")
                        )
                    )
                
                fallback_query = fallback_query.order_by(Product.name.asc())
                products = fallback_query.offset(offset).limit(limit).all()
                
                if products:
                    logger.info(f"✓ Fallback found {len(products)} products: {[p.name for p in products[:3]]}")
                else:
                    logger.warning(f"✗ Fallback also returned 0 products")
            
            # Format response
            result = []
            for product in products:
                current_price = product.sale_price if product.sale_active and product.sale_price else product.price
                stock_status = "Còn hàng" if product.in_stock else "Hết hàng"
                
                result.append({
                    'id': product.id,
                    'slug': product.slug,
                    'name': product.name,
                    'price': float(current_price) if current_price else 0,
                    'sale_price': float(product.sale_price) if product.sale_price else None,
                    'sale_active': product.sale_active,
                    'short_desc': product.short_desc,
                    'stock_status': stock_status,
                    'categories': [cat.name for cat in product.categories] if product.categories else []
                })
            
            # Log final results
            logger.info(f"  ✓ Query returned {len(result)} products: {[p['name'] for p in result[:5]]}")
            
            # If still no results, provide helpful message
            if not result:
                # Log issue if we had text search but got no results
                if params.get('query_text'):
                    logger.warning(f"No products found even in fallback for query: {params.get('query_text')}")
                
                total_products = Product.query.filter(Product.is_active == True).count()
                search_criteria = []
                if params.get('query_text'):
                    search_criteria.append(f"tên chứa '{params['query_text']}'")
                if params.get('category'):
                    search_criteria.append(f"danh mục '{params['category']}'")
                if params.get('price_min') or params.get('price_max'):
                    price_range = []
                    if params.get('price_min'):
                        price_range.append(f"từ {params['price_min']:,}đ")
                    if params.get('price_max'):
                        price_range.append(f"đến {params['price_max']:,}đ")
                    if price_range:
                        search_criteria.append(f"giá {' '.join(price_range)}")
                
                criteria_text = ", ".join(search_criteria) if search_criteria else "tiêu chí đã chọn"
                return {
                    'status': 'not_found',
                    'message': f'Không tìm thấy sản phẩm nào với {criteria_text}. Có {total_products} sản phẩm khác có thể phù hợp.',
                    'data': [],
                    'total': 0
                }
            
            return {
                'status': 'success',
                'data': result,
                'total': len(result)
            }
            
        except Exception as e:
            logger.error(f"Error searching products: {e}")
            return {
                'status': 'error',
                'message': 'Lỗi khi tìm kiếm sản phẩm'
            }
    
    def search_discounted_products(self, params):
        """Search for discounted products"""
        try:
            query = Product.query.filter(
                and_(
                    Product.is_active == True,
                    Product.sale_active == True,
                    Product.sale_price.isnot(None),
                    Product.sale_price < Product.price
                )
            )
            
            # Sort by discount percentage
            query = query.order_by((Product.price - Product.sale_price).desc())
            
            limit = params.get('limit', 10)
            products = query.limit(limit).all()
            
            # If no discounted products found, try to find any products with sale info
            if not products:
                logger.info("No discounted products found, trying to find any products with sale info")
                
                fallback_query = Product.query.filter(
                    and_(
                        Product.is_active == True,
                        or_(
                            Product.sale_active == True,
                            Product.sale_price.isnot(None)
                        )
                    )
                ).order_by(Product.price.desc())
                
                products = fallback_query.limit(limit).all()
            
            result = []
            for product in products:
                if product.sale_price and product.sale_price < product.price:
                    discount_percent = round(((product.price - product.sale_price) / product.price) * 100, 1)
                    result.append({
                        'id': product.id,
                        'slug': product.slug,
                        'name': product.name,
                        'price': float(product.price),
                        'sale_price': float(product.sale_price),
                        'discount_percent': discount_percent,
                        'stock_status': "Còn hàng" if product.in_stock else "Hết hàng",
                        'categories': [cat.name for cat in product.categories] if product.categories else []
                    })
                else:
                    # Product has sale info but no actual discount
                    result.append({
                        'id': product.id,
                        'slug': product.slug,
                        'name': product.name,
                        'price': float(product.price),
                        'sale_price': float(product.sale_price) if product.sale_price else None,
                        'discount_percent': 0,
                        'stock_status': "Còn hàng" if product.in_stock else "Hết hàng",
                        'categories': [cat.name for cat in product.categories] if product.categories else []
                    })
            
            # If still no results, provide helpful message
            if not result:
                total_products = Product.query.filter(Product.is_active == True).count()
                return {
                    'status': 'not_found',
                    'message': f'Hiện tại không có sản phẩm nào đang giảm giá. Có {total_products} sản phẩm đang bán với giá thường.',
                    'data': [],
                    'total': 0
                }
            
            return {
                'status': 'success',
                'data': result,
                'total': len(result)
            }
            
        except Exception as e:
            logger.error(f"Error searching discounted products: {e}")
            return {
                'status': 'error',
                'message': 'Lỗi khi tìm kiếm sản phẩm giảm giá'
            }
    
    def get_top_products(self, params):
        """Get top selling products"""
        try:
            # For now, return products with highest prices as "top products"
            # In a real system, this would be based on sales data
            query = Product.query.filter(Product.is_active == True)
            query = query.order_by(Product.price.desc())
            
            limit = params.get('limit', 5)
            products = query.limit(limit).all()
            
            # If no high-priced products, try to get any products
            if not products:
                logger.info("No high-priced products found, trying to get any products")
                query = Product.query.filter(Product.is_active == True)
                products = query.limit(limit).all()
            
            result = []
            for product in products:
                current_price = product.sale_price if product.sale_active and product.sale_price else product.price
                result.append({
                    'id': product.id,
                    'slug': product.slug,
                    'name': product.name,
                    'price': float(current_price),
                    'sale_price': float(product.sale_price) if product.sale_price else None,
                    'sale_active': product.sale_active,
                    'stock_status': "Còn hàng" if product.in_stock else "Hết hàng",
                    'categories': [cat.name for cat in product.categories] if product.categories else []
                })
            
            # If still no results, provide helpful message
            if not result:
                return {
                    'status': 'not_found',
                    'message': 'Hiện tại không có sản phẩm nào trong hệ thống. Vui lòng thử lại sau.',
                    'data': [],
                    'total': 0
                }
            
            return {
                'status': 'success',
                'data': result,
                'total': len(result)
            }
            
        except Exception as e:
            logger.error(f"Error getting top products: {e}")
            return {
                'status': 'error',
                'message': 'Lỗi khi lấy sản phẩm bán chạy'
            }
    
    def search_combo_gifts(self, params):
        """Search for combo/gift products"""
        try:
            query = Product.query.filter(
                and_(
                    Product.is_active == True,
                    Product.name.ilike('%combo%')
                )
            ).union(
                Product.query.filter(
                    and_(
                        Product.is_active == True,
                        Product.name.ilike('%quà%')
                    )
                )
            ).union(
                Product.query.filter(
                    and_(
                        Product.is_active == True,
                        Product.name.ilike('%set%')
                    )
                )
            )
            
            # Sort by price descending (most expensive first)
            query = query.order_by(Product.price.desc())
            
            limit = params.get('limit', 10)
            products = query.limit(limit).all()
            
            # If no combo products found, try to find products with gift-related keywords
            if not products:
                logger.info("No combo products found, trying to find gift-related products")
                
                gift_keywords = ['quà', 'tặng', 'gift', 'present', 'bộ', 'set', 'combo', 'hộp']
                fallback_query = Product.query.filter(Product.is_active == True)
                
                # Build OR condition for gift keywords
                or_conditions = []
                for keyword in gift_keywords:
                    or_conditions.append(Product.name.ilike(f'%{keyword}%'))
                    or_conditions.append(Product.short_desc.ilike(f'%{keyword}%'))
                
                if or_conditions:
                    fallback_query = fallback_query.filter(or_(*or_conditions))
                    fallback_query = fallback_query.order_by(Product.price.desc())
                    products = fallback_query.limit(limit).all()
            
            result = []
            for product in products:
                current_price = product.sale_price if product.sale_active and product.sale_price else product.price
                result.append({
                    'id': product.id,
                    'slug': product.slug,
                    'name': product.name,
                    'price': float(current_price),
                    'sale_price': float(product.sale_price) if product.sale_price else None,
                    'sale_active': product.sale_active,
                    'stock_status': "Còn hàng" if product.in_stock else "Hết hàng",
                    'categories': [cat.name for cat in product.categories] if product.categories else []
                })
            
            # If still no results, provide helpful message
            if not result:
                total_products = Product.query.filter(Product.is_active == True).count()
                return {
                    'status': 'not_found',
                    'message': f'Hiện tại không có sản phẩm combo/quà tặng nào. Có {total_products} sản phẩm khác có thể phù hợp.',
                    'data': [],
                    'total': 0
                }
            
            return {
                'status': 'success',
                'data': result,
                'total': len(result)
            }
            
        except Exception as e:
            logger.error(f"Error searching combo gifts: {e}")
            return {
                'status': 'error',
                'message': 'Lỗi khi tìm kiếm combo quà tặng'
            }
    
    def search_premium_fruits(self, params):
        """Search for premium fruits (price > 500k)"""
        try:
            query = Product.query.filter(
                and_(
                    Product.is_active == True,
                    Product.price > 500000
                )
            )
            
            # Sort by price descending
            query = query.order_by(Product.price.desc())
            
            limit = params.get('limit', 10)
            products = query.limit(limit).all()
            
            # If no premium fruits found, try to find high-priced products (price > 300k)
            if not products:
                logger.info("No premium fruits found (price > 500k), trying to find high-priced products (price > 300k)")
                
                fallback_query = Product.query.filter(
                    and_(
                        Product.is_active == True,
                        Product.price > 300000
                    )
                ).order_by(Product.price.desc())
                
                products = fallback_query.limit(limit).all()
            
            # If still no results, try to find any products with price > 200k
            if not products:
                logger.info("No high-priced products found, trying to find products with price > 200k")
                
                fallback_query = Product.query.filter(
                    and_(
                        Product.is_active == True,
                        Product.price > 200000
                    )
                ).order_by(Product.price.desc())
                
                products = fallback_query.limit(limit).all()
            
            result = []
            for product in products:
                current_price = product.sale_price if product.sale_active and product.sale_price else product.price
                result.append({
                    'id': product.id,
                    'slug': product.slug,
                    'name': product.name,
                    'price': float(current_price),
                    'sale_price': float(product.sale_price) if product.sale_price else None,
                    'sale_active': product.sale_active,
                    'stock_status': "Còn hàng" if product.in_stock else "Hết hàng",
                    'categories': [cat.name for cat in product.categories] if product.categories else []
                })
            
            # If still no results, provide helpful message
            if not result:
                total_products = Product.query.filter(Product.is_active == True).count()
                return {
                    'status': 'not_found',
                    'message': f'Hiện tại không có hoa quả cao cấp nào (giá > 500k). Có {total_products} sản phẩm khác có thể phù hợp.',
                    'data': [],
                    'total': 0
                }
            
            return {
                'status': 'success',
                'data': result,
                'total': len(result)
            }
            
        except Exception as e:
            logger.error(f"Error searching premium fruits: {e}")
            return {
                'status': 'error',
                'message': 'Lỗi khi tìm kiếm hoa quả cao cấp'
            }
    
    def get_product_reviews(self, params):
        """Get reviews for a specific product"""
        try:
            product_name = params.get('product_name', '').strip()
            if not product_name:
                return {
                    'status': 'error',
                    'message': 'Tên sản phẩm là bắt buộc'
                }
            
            # Find product by name
            product = Product.query.filter(
                and_(
                    Product.is_active == True,
                    or_(
                        Product.name.ilike(f"%{product_name}%"),
                        Product.short_desc.ilike(f"%{product_name}%")
                    )
                )
            ).first()
            
            if not product:
                return {
                    'status': 'not_found',
                    'message': f'Không tìm thấy sản phẩm "{product_name}"'
                }
            
            # Get reviews for the product
            limit = params.get('limit', 5)
            reviews, total = review_repo.get_product_reviews(product.id, page=1, per_page=limit)
            
            result = []
            for review in reviews:
                result.append({
                    'id': review.id,
                    'product_name': product.name,
                    'user_name': review.user_name or 'Khách hàng',
                    'rating': review.rating,
                    'content': review.content,
                    'created_at': review.created_at.strftime('%d/%m/%Y') if review.created_at else None
                })
            
            # If no reviews found, provide helpful message
            if not result:
                return {
                    'status': 'not_found',
                    'message': f'Sản phẩm "{product.name}" hiện chưa có đánh giá nào. Hãy thử sản phẩm khác hoặc quay lại sau khi có khách hàng đánh giá.',
                    'data': [],
                    'total': 0,
                    'product_name': product.name
                }
            
            return {
                'status': 'success',
                'data': result,
                'total': total,
                'product_name': product.name
            }
            
        except Exception as e:
            logger.error(f"Error getting product reviews: {e}")
            return {
                'status': 'error',
                'message': 'Lỗi khi lấy đánh giá sản phẩm'
            }
    
    def search_high_rated_products(self, params):
        """Search for products with high ratings"""
        try:
            min_rating = params.get('min_rating', 4)
            limit = params.get('limit', 10)
            
            # Get products with average rating >= min_rating
            query = db.session.query(
                Product,
                db.func.avg(ProductReview.rating).label('avg_rating'),
                db.func.count(ProductReview.id).label('review_count')
            ).join(
                ProductReview, Product.id == ProductReview.product_id
            ).filter(
                Product.is_active == True
            ).group_by(
                Product.id
            ).having(
                db.func.avg(ProductReview.rating) >= min_rating
            ).order_by(
                db.func.avg(ProductReview.rating).desc(),
                db.func.count(ProductReview.id).desc()
            ).limit(limit)
            
            results = query.all()
            
            # If no products found with exact rating, try to find products with any reviews
            if not results and min_rating >= 4:
                logger.info(f"No products found with rating >= {min_rating}, trying to find any reviewed products")
                
                # Fallback: get products with any reviews, ordered by rating
                fallback_query = db.session.query(
                    Product,
                    db.func.avg(ProductReview.rating).label('avg_rating'),
                    db.func.count(ProductReview.id).label('review_count')
                ).join(
                    ProductReview, Product.id == ProductReview.product_id
                ).filter(
                    Product.is_active == True
                ).group_by(
                    Product.id
                ).order_by(
                    db.func.avg(ProductReview.rating).desc(),
                    db.func.count(ProductReview.id).desc()
                ).limit(limit)
                
                results = fallback_query.all()
            
            result = []
            for product, avg_rating, review_count in results:
                current_price = product.sale_price if product.sale_active and product.sale_price else product.price
                result.append({
                    'id': product.id,
                    'slug': product.slug,
                    'name': product.name,
                    'price': float(current_price),
                    'sale_price': float(product.sale_price) if product.sale_price else None,
                    'sale_active': product.sale_active,
                    'avg_rating': round(float(avg_rating), 1),
                    'review_count': review_count,
                    'stock_status': "Còn hàng" if product.in_stock else "Hết hàng",
                    'categories': [cat.name for cat in product.categories] if product.categories else []
                })
            
            # If still no results, check if there are any reviews at all
            if not result:
                total_reviews = db.session.query(ProductReview).count()
                if total_reviews == 0:
                    return {
                        'status': 'not_found',
                        'message': 'Hiện tại chưa có đánh giá nào trong hệ thống. Vui lòng thử lại sau khi có khách hàng đánh giá sản phẩm.',
                        'data': [],
                        'total': 0
                    }
                else:
                    return {
                        'status': 'not_found',
                        'message': f'Không tìm thấy sản phẩm nào có đánh giá từ {min_rating} sao trở lên. Hiện có {total_reviews} đánh giá trong hệ thống.',
                        'data': [],
                        'total': 0
                    }
            
            return {
                'status': 'success',
                'data': result,
                'total': len(result)
            }
            
        except Exception as e:
            logger.error(f"Error searching high rated products: {e}")
            return {
                'status': 'error',
                'message': 'Lỗi khi tìm kiếm sản phẩm đánh giá cao'
            }
    
    def search_recent_reviews(self, params):
        """Search for recent reviews"""
        try:
            product_name = params.get('product_name', '').strip()
            limit = params.get('limit', 5)
            
            # Build query for recent reviews
            query = db.session.query(ProductReview, Product).join(
                Product, ProductReview.product_id == Product.id
            ).filter(
                Product.is_active == True
            )
            
            # Filter by product name if provided
            if product_name:
                query = query.filter(
                    or_(
                        Product.name.ilike(f"%{product_name}%"),
                        Product.short_desc.ilike(f"%{product_name}%")
                    )
                )
            
            # Order by most recent and limit
            query = query.order_by(ProductReview.created_at.desc()).limit(limit)
            
            results = query.all()
            
            result = []
            for review, product in results:
                result.append({
                    'id': review.id,
                    'product_name': product.name,
                    'user_name': review.user_name or 'Khách hàng',
                    'rating': review.rating,
                    'content': review.content,
                    'created_at': review.created_at.strftime('%d/%m/%Y %H:%M') if review.created_at else None
                })
            
            return {
                'status': 'success',
                'data': result,
                'total': len(result)
            }
            
        except Exception as e:
            logger.error(f"Error searching recent reviews: {e}")
            return {
                'status': 'error',
                'message': 'Lỗi khi tìm kiếm đánh giá mới nhất'
            }

# Initialize dispatcher
dispatcher = BackendDispatcher()

@backend_bp.route('/dispatch', methods=['POST'])
def dispatch_request():
    """
    Dispatch backend requests from AI chatbot
    Expected JSON: {"intent": "INTENT_NAME", "parameters": {...}}
    """
    try:
        data = request.get_json()
        if not data or 'intent' not in data:
            return jsonify({
                'status': 'error',
                'message': 'Intent is required'
            }), 400
        
        intent = data['intent']
        params = data.get('params', data.get('parameters', {}))
        
        logger.info(f"Backend dispatch - Intent: {intent}, Params: {params}")
        
        # Route to appropriate handler
        if intent == 'SEARCH_PRODUCTS':
            result = dispatcher.search_products(params)
        elif intent == 'SEARCH_BY_CATEGORY':
            result = dispatcher.search_products(params)
        elif intent == 'SEARCH_BY_PRICE_RANGE':
            result = dispatcher.search_products(params)
        elif intent == 'SEARCH_DISCOUNTED_PRODUCTS':
            result = dispatcher.search_discounted_products(params)
        elif intent == 'GET_TOP_PRODUCTS':
            result = dispatcher.get_top_products(params)
        elif intent == 'SEARCH_BY_ORIGIN':
            result = dispatcher.search_products(params)
        elif intent == 'SEARCH_COMBO_GIFTS':
            result = dispatcher.search_combo_gifts(params)
        elif intent == 'SEARCH_PREMIUM_FRUITS':
            result = dispatcher.search_premium_fruits(params)
        elif intent == 'SEARCH_SEASONAL_FRUITS':
            result = dispatcher.search_products(params)
        elif intent == 'GET_PRODUCT_REVIEWS':
            result = dispatcher.get_product_reviews(params)
        elif intent == 'SEARCH_HIGH_RATED_PRODUCTS':
            result = dispatcher.search_high_rated_products(params)
        elif intent == 'SEARCH_RECENT_REVIEWS':
            result = dispatcher.search_recent_reviews(params)
        else:
            result = {
                'status': 'error',
                'message': f'Unknown intent: {intent}'
            }
        
        logger.info(f"Backend dispatch result: {result}")
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Backend dispatch error: {e}")
        return jsonify({
            'status': 'error',
            'message': 'Internal server error'
        }), 500

@backend_bp.route('/health', methods=['GET'])
def backend_health():
    """Health check for backend service"""
    try:
        # Test database connection
        db.session.execute(text('SELECT 1'))
        return jsonify({
            'status': 'healthy',
            'service': 'backend',
            'database': 'connected'
        })
    except Exception as e:
        return jsonify({
            'status': 'unhealthy',
            'service': 'backend',
            'database': 'disconnected',
            'error': str(e)
        }), 500
