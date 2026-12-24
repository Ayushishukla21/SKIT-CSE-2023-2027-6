-- SmartCart AI - MySQL schema
-- Matches docs/API_CONTRACT.md v1.0 and docs/DATA_SCHEMA.md v1.0
--
-- Usage (after creating an empty `smartcart` database):
--   mysql -u root -p smartcart < schema.sql

CREATE TABLE IF NOT EXISTS platforms (
    id   INT PRIMARY KEY,
    name VARCHAR(50) NOT NULL UNIQUE
);

-- Fixed platform IDs - never change these (see API_CONTRACT.md section 1)
INSERT INTO platforms (id, name) VALUES
    (1, 'Blinkit'),
    (2, 'Zepto'),
    (3, 'Instamart'),
    (4, 'Flipkart Minutes')
ON DUPLICATE KEY UPDATE name = VALUES(name);

CREATE TABLE IF NOT EXISTS products (
    id         INT PRIMARY KEY,
    name       VARCHAR(150) NOT NULL,
    brand      VARCHAR(80)  NOT NULL,
    category   VARCHAR(50)  NOT NULL,
    quantity   DECIMAL(10,2) NOT NULL,
    unit       VARCHAR(10)  NOT NULL,
    image_url  VARCHAR(255) NULL,
    INDEX idx_products_category (category),
    INDEX idx_products_name (name),
    INDEX idx_products_brand (brand)
);

-- One CURRENT price per product per platform (changes are logged in price_history)
CREATE TABLE IF NOT EXISTS prices (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    product_id  INT NOT NULL,
    platform_id INT NOT NULL,
    price       DECIMAL(10,2) NULL,     -- NULL only when available = FALSE
    currency    VARCHAR(10) NOT NULL DEFAULT 'INR',
    available   BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at  DATETIME NOT NULL,
    source      VARCHAR(20) NOT NULL DEFAULT 'demo',  -- demo | manual | authorized
    pincode     VARCHAR(6) NULL,
    CONSTRAINT fk_prices_product
        FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE CASCADE,
    CONSTRAINT fk_prices_platform
        FOREIGN KEY (platform_id) REFERENCES platforms (id) ON DELETE CASCADE,
    CONSTRAINT uq_prices_product_platform UNIQUE (product_id, platform_id)
);

-- Append-only log of price changes written by the price-monitoring workflow
-- (app/services/price_monitor_service.py). `prices` stays the single source
-- of the CURRENT price; this table only records what it used to be.
CREATE TABLE IF NOT EXISTS price_history (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    product_id  INT NOT NULL,
    platform_id INT NOT NULL,
    price       DECIMAL(10,2) NULL,     -- NULL when available = FALSE
    currency    VARCHAR(10) NOT NULL DEFAULT 'INR',
    available   BOOLEAN NOT NULL,
    recorded_at DATETIME NOT NULL,      -- observation time (UTC)
    source      VARCHAR(20) NOT NULL DEFAULT 'demo',
    pincode     VARCHAR(6) NULL,
    INDEX idx_history_product_platform (product_id, platform_id, recorded_at),
    CONSTRAINT fk_history_product
        FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE CASCADE,
    CONSTRAINT fk_history_platform
        FOREIGN KEY (platform_id) REFERENCES platforms (id) ON DELETE CASCADE,
    CONSTRAINT uq_history_obs UNIQUE (product_id, platform_id, recorded_at)
);

CREATE TABLE IF NOT EXISTS offers (
    id               INT PRIMARY KEY,
    product_id       INT NOT NULL,
    platform_id      INT NOT NULL,
    title            VARCHAR(100) NOT NULL,
    description      TEXT NULL,
    discount_amount  DECIMAL(10,2) NULL,
    is_active        BOOLEAN NOT NULL DEFAULT TRUE,
    INDEX idx_offers_product_platform (product_id, platform_id),
    CONSTRAINT fk_offers_product
        FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE CASCADE,
    CONSTRAINT fk_offers_platform
        FOREIGN KEY (platform_id) REFERENCES platforms (id) ON DELETE CASCADE
);

-- Platform-specific collection status and audit log (used by collector/monitoring services)
CREATE TABLE IF NOT EXISTS platform_collection_status (
    platform_id      INT PRIMARY KEY,
    access_status    VARCHAR(20) NOT NULL DEFAULT 'UNAVAILABLE', -- AUTHORIZED | DEMO | UNAVAILABLE
    last_status      VARCHAR(20) NOT NULL DEFAULT 'unavailable', -- success | unavailable | failed
    last_pincode     VARCHAR(6) NULL,
    last_run_at      DATETIME NULL,
    last_success_at  DATETIME NULL,
    last_error       VARCHAR(255) NULL,
    records_applied  INT NOT NULL DEFAULT 0,
    CONSTRAINT fk_platform_status_platform
        FOREIGN KEY (platform_id) REFERENCES platforms (id) ON DELETE CASCADE
);

INSERT INTO platform_collection_status (platform_id, access_status, last_status) VALUES
    (1, 'UNAVAILABLE', 'unavailable'),
    (2, 'UNAVAILABLE', 'unavailable'),
    (3, 'UNAVAILABLE', 'unavailable'),
    (4, 'UNAVAILABLE', 'unavailable')
ON DUPLICATE KEY UPDATE platform_id = VALUES(platform_id);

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
);

-- Reserved for a later milestone (see DATA_SCHEMA.md section 8) - not used yet:
-- users, recommendations, alerts, budgets, product_aliases
