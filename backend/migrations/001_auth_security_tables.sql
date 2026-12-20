-- 001_auth_security_tables.sql
-- Versioned migration for persistent auth security state (Day 2 & Day 3)

CREATE TABLE IF NOT EXISTS revoked_tokens (
    token_hash VARCHAR(64) PRIMARY KEY,
    expires_at DATETIME NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS rate_limits (
    id INT AUTO_INCREMENT PRIMARY KEY,
    limit_key VARCHAR(255) NOT NULL,
    hit_at DOUBLE NOT NULL,
    INDEX idx_rl_key_time (limit_key, hit_at)
);

CREATE TABLE IF NOT EXISTS otp_codes (
    phone_e164 VARCHAR(32) PRIMARY KEY,
    otp_hash   VARCHAR(64) NOT NULL,
    expires_at DATETIME NOT NULL,
    attempts   INT DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
