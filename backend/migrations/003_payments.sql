-- 003_payments.sql
-- Payment tracking for teleconsultations, subscriptions, and emergency fees (Day 8)

CREATE TABLE IF NOT EXISTS payments (
    id                INT AUTO_INCREMENT PRIMARY KEY,
    user_id           INT NOT NULL,
    appointment_id    INT DEFAULT NULL,
    emergency_case_id VARCHAR(64) DEFAULT NULL,
    purpose           VARCHAR(100) NOT NULL DEFAULT 'teleconsultation',
    amount_paise      INT NOT NULL,
    currency          VARCHAR(10) NOT NULL DEFAULT 'INR',
    provider          VARCHAR(30) NOT NULL DEFAULT 'razorpay',
    order_id          VARCHAR(120) NOT NULL,
    payment_id        VARCHAR(120) DEFAULT NULL,
    signature         VARCHAR(255) DEFAULT NULL,
    status            VARCHAR(30) NOT NULL DEFAULT 'created',
    demo_mode         TINYINT(1) NOT NULL DEFAULT 0,
    created_at        DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at        DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_payments_order (order_id),
    INDEX idx_payments_user (user_id),
    INDEX idx_payments_status (status)
);
