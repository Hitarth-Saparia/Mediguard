-- 002_verification_status.sql
-- Doctor & Pharmacy license verification workflow (Day 6)

CREATE TABLE IF NOT EXISTS verification_requests (
    id                INT AUTO_INCREMENT PRIMARY KEY,
    user_id           INT NOT NULL,
    role              VARCHAR(30) NOT NULL,
    license_number    VARCHAR(100) NOT NULL,
    organization_name VARCHAR(200) DEFAULT '',
    document_url      VARCHAR(500) DEFAULT '',
    status            VARCHAR(20) NOT NULL DEFAULT 'pending',
    admin_notes       TEXT DEFAULT NULL,
    reviewed_by       INT DEFAULT NULL,
    reviewed_at       DATETIME DEFAULT NULL,
    created_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at        DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_verification_user (user_id),
    INDEX idx_verification_status (status)
);
