"""
Loads data/products.csv, data/prices.csv and data/offers.csv into MySQL.

Run this after schema.sql has created the tables:

    python seed.py

Safe to re-run: every row is inserted with ON DUPLICATE KEY UPDATE, so
running it again just refreshes the same rows instead of erroring out.
"""

import csv
import os

from dotenv import load_dotenv

load_dotenv()

from app.db.connection import get_connection  # noqa: E402

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")


def _read_csv(filename):
    path = os.path.join(DATA_DIR, filename)
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _to_bool(value):
    return str(value).strip().lower() == "true"


def _to_decimal_or_none(value):
    value = (value or "").strip()
    return value if value != "" else None


def _to_mysql_datetime(iso_timestamp):
    # "2026-09-01T10:00:00Z" -> "2026-09-01 10:00:00"
    return iso_timestamp.strip().replace("T", " ").replace("Z", "")


def seed_products(cursor):
    rows = _read_csv("products.csv")
    for row in rows:
        cursor.execute(
            """
            INSERT INTO products (id, name, brand, category, quantity, unit, image_url)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                name = VALUES(name),
                brand = VALUES(brand),
                category = VALUES(category),
                quantity = VALUES(quantity),
                unit = VALUES(unit),
                image_url = VALUES(image_url)
            """,
            (
                int(row["id"]),
                row["name"],
                row["brand"],
                row["category"],
                row["quantity"],
                row["unit"],
                row["image_url"] or None,
            ),
        )
    print(f"Seeded {len(rows)} products")


def migrate(cursor):
    """Adds columns/tables introduced after a database was first created (safe to re-run)."""
    for table in ("prices", "price_history"):
        cursor.execute(f"SHOW COLUMNS FROM {table} LIKE 'source'")
        if not cursor.fetchall():
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN source VARCHAR(20) NOT NULL DEFAULT 'demo'")
        cursor.execute(f"SHOW COLUMNS FROM {table} LIKE 'pincode'")
        if not cursor.fetchall():
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN pincode VARCHAR(6) NULL")

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS platform_collection_status (
            platform_id      INT PRIMARY KEY,
            access_status    VARCHAR(20) NOT NULL DEFAULT 'UNAVAILABLE',
            last_status      VARCHAR(20) NOT NULL DEFAULT 'unavailable',
            last_pincode     VARCHAR(6) NULL,
            last_run_at      DATETIME NULL,
            last_success_at  DATETIME NULL,
            last_error       VARCHAR(255) NULL,
            records_applied  INT NOT NULL DEFAULT 0,
            CONSTRAINT fk_platform_status_platform
                FOREIGN KEY (platform_id) REFERENCES platforms (id) ON DELETE CASCADE
        )
        """
    )
    cursor.execute(
        """
        INSERT INTO platform_collection_status (platform_id, access_status, last_status) VALUES
            (1, 'UNAVAILABLE', 'unavailable'),
            (2, 'UNAVAILABLE', 'unavailable'),
            (3, 'UNAVAILABLE', 'unavailable'),
            (4, 'UNAVAILABLE', 'unavailable')
        ON DUPLICATE KEY UPDATE platform_id = VALUES(platform_id)
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS collection_runs (
            id                INT AUTO_INCREMENT PRIMARY KEY,
            platform_id       INT NOT NULL,
            pincode           VARCHAR(6) NULL,
            source_mode       VARCHAR(20) NOT NULL,
            status            VARCHAR(20) NOT NULL,
            records_seen      INT NOT NULL DEFAULT 0,
            records_applied   INT NOT NULL DEFAULT 0,
            records_unchanged INT NOT NULL DEFAULT 0,
            records_rejected  INT NOT NULL DEFAULT 0,
            error_message     VARCHAR(255) NULL,
            started_at        DATETIME NOT NULL,
            finished_at       DATETIME NOT NULL,
            INDEX idx_collection_runs_platform (platform_id, started_at),
            CONSTRAINT fk_collection_runs_platform
                FOREIGN KEY (platform_id) REFERENCES platforms (id) ON DELETE CASCADE
        )
        """
    )


def seed_prices(cursor):
    rows = _read_csv("prices.csv")
    for row in rows:
        cursor.execute(
            """
            INSERT INTO prices (product_id, platform_id, price, currency, available, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                price = IF(source = 'demo', VALUES(price), price),
                currency = IF(source = 'demo', VALUES(currency), currency),
                available = IF(source = 'demo', VALUES(available), available),
                updated_at = IF(source = 'demo', VALUES(updated_at), updated_at)
            """,
            (
                int(row["product_id"]),
                int(row["platform_id"]),
                _to_decimal_or_none(row["price"]),
                row["currency"],
                _to_bool(row["available"]),
                _to_mysql_datetime(row["updated_at"]),
            ),
        )
    print(f"Seeded {len(rows)} price rows")


def seed_offers(cursor):
    rows = _read_csv("offers.csv")
    for row in rows:
        cursor.execute(
            """
            INSERT INTO offers (id, product_id, platform_id, title, description, discount_amount, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                product_id = VALUES(product_id),
                platform_id = VALUES(platform_id),
                title = VALUES(title),
                description = VALUES(description),
                discount_amount = VALUES(discount_amount),
                is_active = VALUES(is_active)
            """,
            (
                int(row["id"]),
                int(row["product_id"]),
                int(row["platform_id"]),
                row["title"],
                row["description"] or None,
                _to_decimal_or_none(row["discount_amount"]),
                _to_bool(row["is_active"]),
            ),
        )
    print(f"Seeded {len(rows)} offer rows")


def main():
    conn = get_connection()
    try:
        cursor = conn.cursor()
        migrate(cursor)
        seed_products(cursor)
        seed_prices(cursor)
        seed_offers(cursor)
        conn.commit()
        cursor.close()
        print("Seed complete.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
