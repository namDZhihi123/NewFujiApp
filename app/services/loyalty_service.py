"""Loyalty points + preference tracking.

- Identify customer by normalized phone number (digits only).
- Award points for paid orders.
- Track purchased categories to power personalized offers.

This app does not use Alembic; tables are created via runtime migrations.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from sqlalchemy import text


def normalize_phone(phone: str) -> str:
    return ''.join(ch for ch in (phone or '').strip() if ch.isdigit())


@dataclass(frozen=True)
class CategoryStat:
    slug: str
    name: str
    purchase_qty: int


@dataclass(frozen=True)
class LoyaltyTransaction:
    order_code: Optional[str]
    points_delta: int
    reason: str
    created_at: Optional[str]


class LoyaltyService:
    COUPON_TIERS = [
        # Highest tier first (picked as “best”)
        {'code': 'FUJI15', 'min_points': 200, 'percent': 15, 'cap_vnd': 150_000},
        {'code': 'FUJI10', 'min_points': 100, 'percent': 10, 'cap_vnd': 100_000},
        {'code': 'FUJI5', 'min_points': 50, 'percent': 5, 'cap_vnd': 50_000},
    ]

    @staticmethod
    def points_from_amount_vnd(amount_vnd: int) -> int:
        """Simple rule: 1 point per 10,000 VND."""
        try:
            amount = int(amount_vnd)
        except Exception:
            return 0
        if amount <= 0:
            return 0
        return max(0, amount // 10_000)

    @staticmethod
    def ensure_account(db_session, phone: str, user_id: Optional[str] = None) -> None:
        phone_n = normalize_phone(phone)
        if not phone_n:
            return

        db_session.execute(
            text(
                """
                INSERT INTO loyalty_accounts (user_id, phone)
                VALUES (:user_id, :phone)
                ON DUPLICATE KEY UPDATE user_id = COALESCE(VALUES(user_id), loyalty_accounts.user_id)
                """
            ),
            {'user_id': user_id, 'phone': phone_n},
        )

    @staticmethod
    def has_order_points_transaction(db_session, phone: str, order_code: str) -> bool:
        phone_n = normalize_phone(phone)
        if not phone_n or not order_code:
            return False

        existing = db_session.execute(
            text(
                """
                SELECT id
                FROM loyalty_transactions
                WHERE phone = :phone
                  AND order_code = :order_code
                  AND reason = 'order_paid'
                LIMIT 1
                """
            ),
            {'phone': phone_n, 'order_code': order_code},
        ).fetchone()
        return existing is not None

    @staticmethod
    def award_points_for_paid_order(db_session, *, order_code: str, phone: str, amount_vnd: int, user_id: Optional[str] = None) -> int:
        """Idempotently award points for a paid order.

        Returns the number of points awarded (0 if already awarded).
        """
        phone_n = normalize_phone(phone)
        if not phone_n or not order_code:
            return 0

        LoyaltyService.ensure_account(db_session, phone_n, user_id=user_id)

        if LoyaltyService.has_order_points_transaction(db_session, phone_n, order_code):
            return 0

        points = LoyaltyService.points_from_amount_vnd(amount_vnd)
        if points <= 0:
            return 0

        db_session.execute(
            text(
                """
                INSERT INTO loyalty_transactions (phone, order_code, points_delta, reason)
                VALUES (:phone, :order_code, :points_delta, 'order_paid')
                """
            ),
            {'phone': phone_n, 'order_code': order_code, 'points_delta': int(points)},
        )

        db_session.execute(
            text(
                """
                UPDATE loyalty_accounts
                SET points_balance = points_balance + :points_delta,
                    updated_at = CURRENT_TIMESTAMP
                WHERE phone = :phone
                """
            ),
            {'phone': phone_n, 'points_delta': int(points)},
        )

        return int(points)

    @staticmethod
    def update_category_stats_for_order(db_session, *, order_code: str, phone: str) -> None:
        """Increment purchased category stats for a given order."""
        phone_n = normalize_phone(phone)
        if not phone_n or not order_code:
            return

        rows = db_session.execute(
            text(
                """
                SELECT pc.category_id AS category_id, SUM(oi.qty) AS qty
                FROM orders o
                JOIN order_items oi ON oi.order_id = o.id
                JOIN product_categories pc ON pc.product_id = oi.product_id
                WHERE o.order_code = :order_code
                GROUP BY pc.category_id
                """
            ),
            {'order_code': order_code},
        ).fetchall()

        for category_id, qty in rows:
            if not category_id or not qty:
                continue
            db_session.execute(
                text(
                    """
                    INSERT INTO loyalty_category_stats (phone, category_id, purchase_qty)
                    VALUES (:phone, :category_id, :purchase_qty)
                    ON DUPLICATE KEY UPDATE
                      purchase_qty = purchase_qty + VALUES(purchase_qty),
                      updated_at = CURRENT_TIMESTAMP
                    """
                ),
                {'phone': phone_n, 'category_id': int(category_id), 'purchase_qty': int(qty)},
            )

    @staticmethod
    def get_points_balance(db_session, phone: str) -> int:
        phone_n = normalize_phone(phone)
        if not phone_n:
            return 0

        row = db_session.execute(
            text("SELECT points_balance FROM loyalty_accounts WHERE phone = :phone"),
            {'phone': phone_n},
        ).fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    @staticmethod
    def is_returning_customer(db_session, *, user_id: Optional[str], phone: Optional[str]) -> bool:
        """A customer is considered 'returning' if they have at least 1 completed/paid order.

        Note: COD orders become eligible once the user confirms receipt.
        """
        user_id_s = str(user_id).strip() if user_id is not None else ''
        phone_n = normalize_phone(phone or '')

        if not user_id_s and not phone_n:
            return False

        if user_id_s:
            count = db_session.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM orders
                    WHERE user_id = :user_id
                                            AND (
                                                payment_status IN ('paid', 'mock_paid')
                                                OR status = 'completed'
                                            )
                    """
                ),
                {'user_id': user_id_s},
            ).scalar()
            return int(count or 0) >= 1

        count = db_session.execute(
            text(
                """
                SELECT COUNT(*)
                FROM orders
                WHERE phone = :phone
                                    AND (
                                        payment_status IN ('paid', 'mock_paid')
                                        OR status = 'completed'
                                    )
                """
            ),
            {'phone': phone_n},
        ).scalar()
        return int(count or 0) >= 1

    @staticmethod
    def get_available_coupons(db_session, *, user_id: Optional[str], phone: str, subtotal_vnd: int) -> list[dict]:
        """Return a list of eligible coupon offers for the given customer + cart subtotal."""
        phone_n = normalize_phone(phone)
        if not phone_n:
            return []

        if not LoyaltyService.is_returning_customer(db_session, user_id=user_id, phone=phone_n):
            return []

        points = LoyaltyService.get_points_balance(db_session, phone_n)
        if points <= 0:
            return []

        try:
            subtotal = int(subtotal_vnd)
        except Exception:
            subtotal = 0

        offers: list[dict] = []
        for tier in LoyaltyService.COUPON_TIERS:
            if points < int(tier['min_points']):
                continue
            percent = int(tier['percent'])
            cap = int(tier['cap_vnd'])
            discount = int((subtotal * percent) // 100)
            discount = max(0, min(discount, cap))

            offers.append(
                {
                    'code': str(tier['code']),
                    'percent': percent,
                    'cap_vnd': cap,
                    'min_points': int(tier['min_points']),
                    'discount_preview_vnd': discount,
                }
            )

        return offers

    @staticmethod
    def calculate_discount_for_code(
        db_session,
        *,
        user_id: Optional[str],
        phone: str,
        subtotal_vnd: int,
        code: Optional[str],
    ) -> tuple[Optional[str], int]:
        """Validate a coupon code and return (normalized_code, discount_amount_vnd).

        Returns (None, 0) if no code provided.
        Raises ValueError if code is provided but not eligible.
        """
        raw = (code or '').strip().upper()
        if not raw:
            return None, 0

        offers = LoyaltyService.get_available_coupons(db_session, user_id=user_id, phone=phone, subtotal_vnd=subtotal_vnd)
        for offer in offers:
            if str(offer['code']).upper() == raw:
                return raw, int(offer.get('discount_preview_vnd') or 0)

        raise ValueError("Mã ưu đãi không hợp lệ hoặc bạn chưa đủ điều kiện.")

    @staticmethod
    def get_top_categories(db_session, phone: str, limit: int = 4) -> list[CategoryStat]:
        phone_n = normalize_phone(phone)
        if not phone_n:
            return []

        rows = db_session.execute(
            text(
                """
                SELECT c.slug, c.name, s.purchase_qty
                FROM loyalty_category_stats s
                JOIN categories c ON c.id = s.category_id
                WHERE s.phone = :phone
                ORDER BY s.purchase_qty DESC
                LIMIT :limit
                """
            ),
            {'phone': phone_n, 'limit': int(limit)},
        ).fetchall()

        return [CategoryStat(slug=r[0], name=r[1], purchase_qty=int(r[2] or 0)) for r in rows]

    @staticmethod
    def get_recent_transactions(db_session, phone: str, limit: int = 10) -> list[LoyaltyTransaction]:
        phone_n = normalize_phone(phone)
        if not phone_n:
            return []

        rows = db_session.execute(
            text(
                """
                SELECT order_code, points_delta, reason, DATE_FORMAT(created_at, '%d/%m/%Y %H:%i') AS created_at
                FROM loyalty_transactions
                WHERE phone = :phone
                ORDER BY created_at DESC, id DESC
                LIMIT :limit
                """
            ),
            {'phone': phone_n, 'limit': int(limit)},
        ).fetchall()

        return [
            LoyaltyTransaction(
                order_code=r[0],
                points_delta=int(r[1] or 0),
                reason=str(r[2] or ''),
                created_at=r[3],
            )
            for r in rows
        ]
