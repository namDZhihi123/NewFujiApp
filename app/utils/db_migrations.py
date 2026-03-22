"""Lightweight runtime migrations for existing databases.

This project is not using Alembic migrations. Some deployments are created
from older SQL dumps; these helpers make the schema compatible with the
current SQLAlchemy models.
"""

from __future__ import annotations

import logging

from sqlalchemy import text

from app.extensions import db

logger = logging.getLogger(__name__)


def ensure_orders_momo_columns() -> None:
    """Ensure MoMo tracking columns exist in `orders`.

    Fixes: sqlalchemy.exc.OperationalError (1054) Unknown column
    'orders.momo_request_id' / 'orders.momo_trans_id'.
    """

    # Run inside an app context; db.engine must be configured.
    try:
        with db.engine.begin() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT COLUMN_NAME
                    FROM INFORMATION_SCHEMA.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'orders'
                      AND COLUMN_NAME IN ('momo_request_id', 'momo_trans_id')
                    """
                )
            ).fetchall()

            existing = {r[0] for r in rows}

            if 'momo_request_id' not in existing:
                logger.warning("Adding missing column orders.momo_request_id")
                conn.execute(text("ALTER TABLE orders ADD COLUMN momo_request_id VARCHAR(50) NULL"))

            if 'momo_trans_id' not in existing:
                logger.warning("Adding missing column orders.momo_trans_id")
                conn.execute(text("ALTER TABLE orders ADD COLUMN momo_trans_id VARCHAR(50) NULL"))

    except Exception as exc:
        # Don't crash the whole app: log a clear error so admins can run momo_migration.sql manually.
        logger.error(
            "Failed to ensure MoMo columns on orders table. "
            "You may need to run momo_migration.sql manually. Error: %s",
            exc,
        )


def ensure_orders_discount_columns() -> None:
    """Ensure discount columns exist in `orders`.

    Adds:
    - orders.discount_code (VARCHAR)
    - orders.discount_amount (DECIMAL)
    """

    try:
        dialect = db.engine.dialect.name
        if dialect not in {'mysql', 'mariadb'}:
            return

        with db.engine.begin() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT COLUMN_NAME
                    FROM INFORMATION_SCHEMA.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'orders'
                      AND COLUMN_NAME IN ('discount_code', 'discount_amount')
                    """
                )
            ).fetchall()

            existing = {r[0] for r in rows}

            if 'discount_code' not in existing:
                logger.warning("Adding missing column orders.discount_code")
                conn.execute(text("ALTER TABLE orders ADD COLUMN discount_code VARCHAR(30) NULL"))

            if 'discount_amount' not in existing:
                logger.warning("Adding missing column orders.discount_amount")
                conn.execute(text("ALTER TABLE orders ADD COLUMN discount_amount DECIMAL(12,2) NOT NULL DEFAULT 0"))

    except Exception as exc:
        logger.error(
            "Failed to ensure discount columns on orders table. Error: %s",
            exc,
        )


def ensure_products_schema() -> None:
    """Ensure product tables/columns exist for admin product create/edit."""

    try:
        dialect = db.engine.dialect.name
        if dialect not in {'mysql', 'mariadb'}:
            return

        with db.engine.begin() as conn:
            # Ensure product_stock table exists (some old dumps may miss it)
            stock_table = conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM INFORMATION_SCHEMA.TABLES
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'product_stock'
                    """
                )
            ).scalar()

            if not stock_table:
                logger.warning("Creating missing table product_stock")
                conn.execute(
                    text(
                        """
                        CREATE TABLE product_stock (
                          product_id BIGINT NOT NULL,
                          qty_on_hand INT NOT NULL DEFAULT 0,
                          updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                          PRIMARY KEY (product_id)
                        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                        """
                    )
                )
                # Add FK if possible
                try:
                    conn.execute(
                        text(
                            """
                            ALTER TABLE product_stock
                            ADD CONSTRAINT fk_stock_product
                            FOREIGN KEY (product_id) REFERENCES products(id)
                            ON DELETE CASCADE
                            """
                        )
                    )
                except Exception:
                    # Ignore if constraint already exists or can't be created
                    pass

            # Ensure essential columns exist on products
            required_columns = {
                'slug': "ALTER TABLE products ADD COLUMN slug VARCHAR(255) NULL",
                'short_desc': "ALTER TABLE products ADD COLUMN short_desc TEXT NULL",
                'image_url': "ALTER TABLE products ADD COLUMN image_url VARCHAR(1024) NULL",
                'sale_price': "ALTER TABLE products ADD COLUMN sale_price DECIMAL(12,2) NULL",
                'sale_start': "ALTER TABLE products ADD COLUMN sale_start DATETIME NULL",
                'sale_end': "ALTER TABLE products ADD COLUMN sale_end DATETIME NULL",
                'sale_active': "ALTER TABLE products ADD COLUMN sale_active TINYINT(1) NOT NULL DEFAULT 0",
                'is_active': "ALTER TABLE products ADD COLUMN is_active TINYINT(1) NOT NULL DEFAULT 1",
            }

            rows = conn.execute(
                text(
                    """
                    SELECT COLUMN_NAME
                    FROM INFORMATION_SCHEMA.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'products'
                    """
                )
            ).fetchall()
            existing = {r[0] for r in rows}

            for col, ddl in required_columns.items():
                if col not in existing:
                    logger.warning("Adding missing column products.%s", col)
                    conn.execute(text(ddl))

    except Exception as exc:
        logger.error(
            "Failed to ensure products schema. You may need to re-import fuji (1).sql or run manual ALTER TABLE. Error: %s",
            exc,
        )


def ensure_offer_subscriptions_schema() -> None:
    """Ensure offer_subscriptions table exists for promo phone signups."""

    try:
        dialect = db.engine.dialect.name
        if dialect not in {'mysql', 'mariadb'}:
            return

        with db.engine.begin() as conn:
            table_exists = conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM INFORMATION_SCHEMA.TABLES
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'offer_subscriptions'
                    """
                )
            ).scalar()

            if not table_exists:
                logger.warning("Creating missing table offer_subscriptions")
                conn.execute(
                    text(
                        """
                        CREATE TABLE offer_subscriptions (
                          id BIGINT NOT NULL AUTO_INCREMENT,
                          user_id VARCHAR(36) NULL,
                          phone VARCHAR(20) NOT NULL,
                          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                          PRIMARY KEY (id),
                          UNIQUE KEY uniq_offer_phone (phone)
                        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                        """
                    )
                )
    except Exception as exc:
        logger.error(
            "Failed to ensure offer_subscriptions schema. Error: %s",
            exc,
        )


def ensure_loyalty_schema() -> None:
    """Ensure loyalty points + preference tables exist."""

    try:
        dialect = db.engine.dialect.name
        if dialect not in {'mysql', 'mariadb'}:
            return

        with db.engine.begin() as conn:
            # loyalty_accounts
            accounts_exists = conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM INFORMATION_SCHEMA.TABLES
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'loyalty_accounts'
                    """
                )
            ).scalar()

            if not accounts_exists:
                logger.warning("Creating missing table loyalty_accounts")
                conn.execute(
                    text(
                        """
                        CREATE TABLE loyalty_accounts (
                          id BIGINT NOT NULL AUTO_INCREMENT,
                          user_id VARCHAR(36) NULL,
                          phone VARCHAR(20) NOT NULL,
                          points_balance INT NOT NULL DEFAULT 0,
                          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                          updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                          PRIMARY KEY (id),
                          UNIQUE KEY uniq_loyalty_phone (phone)
                        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                        """
                    )
                )

            # loyalty_transactions
            tx_exists = conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM INFORMATION_SCHEMA.TABLES
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'loyalty_transactions'
                    """
                )
            ).scalar()

            if not tx_exists:
                logger.warning("Creating missing table loyalty_transactions")
                conn.execute(
                    text(
                        """
                        CREATE TABLE loyalty_transactions (
                          id BIGINT NOT NULL AUTO_INCREMENT,
                          phone VARCHAR(20) NOT NULL,
                          order_code VARCHAR(20) NULL,
                          points_delta INT NOT NULL,
                          reason VARCHAR(50) NOT NULL,
                          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                          PRIMARY KEY (id),
                          UNIQUE KEY uniq_loyalty_tx (phone, order_code, reason)
                        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                        """
                    )
                )

            # loyalty_category_stats
            stats_exists = conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM INFORMATION_SCHEMA.TABLES
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'loyalty_category_stats'
                    """
                )
            ).scalar()

            if not stats_exists:
                logger.warning("Creating missing table loyalty_category_stats")
                conn.execute(
                    text(
                        """
                        CREATE TABLE loyalty_category_stats (
                          id BIGINT NOT NULL AUTO_INCREMENT,
                          phone VARCHAR(20) NOT NULL,
                          category_id BIGINT NOT NULL,
                          purchase_qty INT NOT NULL DEFAULT 0,
                          updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                          PRIMARY KEY (id),
                          UNIQUE KEY uniq_loyalty_cat (phone, category_id),
                          KEY idx_loyalty_cat_phone (phone)
                        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                        """
                    )
                )
    except Exception as exc:
        logger.error(
            "Failed to ensure loyalty schema. Error: %s",
            exc,
        )


def ensure_inventory_tables() -> None:
    """Ensure suppliers and stock_movements tables exist.
    
    Creates tables for inventory management feature.
    """
    try:
        dialect = db.engine.dialect.name
        if dialect not in {'mysql', 'mariadb'}:
            return

        with db.engine.begin() as conn:
            # Check if suppliers table exists
            suppliers_exists = conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM INFORMATION_SCHEMA.TABLES
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'suppliers'
                    """
                )
            ).scalar()

            if not suppliers_exists:
                logger.warning("Creating missing table suppliers")
                conn.execute(
                    text(
                        """
                        CREATE TABLE suppliers (
                          id BIGINT NOT NULL AUTO_INCREMENT,
                          name VARCHAR(255) NOT NULL,
                          phone VARCHAR(30) DEFAULT NULL,
                          address TEXT DEFAULT NULL,
                          country VARCHAR(100) DEFAULT NULL,
                          is_active TINYINT(1) NOT NULL DEFAULT 1,
                          created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                          updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                          PRIMARY KEY (id)
                        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                        """
                    )
                )

            # Check if stock_movements table exists
            movements_exists = conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM INFORMATION_SCHEMA.TABLES
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'stock_movements'
                    """
                )
            ).scalar()

            if not movements_exists:
                logger.warning("Creating missing table stock_movements")
                conn.execute(
                    text(
                        """
                        CREATE TABLE stock_movements (
                          id BIGINT NOT NULL AUTO_INCREMENT,
                          product_id BIGINT NOT NULL,
                          movement_type ENUM('in', 'out') NOT NULL,
                          reason ENUM('purchase', 'sale', 'return', 'adjustment', 'waste') NOT NULL,
                          quantity INT NOT NULL,
                          supplier_id BIGINT DEFAULT NULL,
                          origin_country VARCHAR(100) DEFAULT NULL,
                          unit_cost DECIMAL(12,2) DEFAULT NULL,
                          reference_code VARCHAR(50) DEFAULT NULL,
                          notes TEXT DEFAULT NULL,
                          created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                          PRIMARY KEY (id),
                          KEY idx_movement_product (product_id),
                          KEY idx_movement_type (movement_type),
                          KEY idx_movement_reason (reason),
                          KEY idx_movement_date (created_at),
                          KEY idx_movement_supplier (supplier_id),
                          CONSTRAINT fk_movement_product FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE CASCADE,
                          CONSTRAINT fk_movement_supplier FOREIGN KEY (supplier_id) REFERENCES suppliers (id) ON DELETE SET NULL
                        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                        """
                    )
                )

    except Exception as exc:
        logger.error(
            "Failed to ensure inventory tables. Error: %s",
            exc,
        )
