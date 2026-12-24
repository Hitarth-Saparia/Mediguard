-- 004_notification_logs.sql
-- Transactional email & SMS delivery audit log (Day 9)

CREATE TABLE IF NOT EXISTS notification_logs (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    user_id       INT DEFAULT NULL,
    channel       VARCHAR(20) NOT NULL,
    recipient     VARCHAR(255) NOT NULL,
    subject       VARCHAR(255) DEFAULT '',
    message       TEXT NOT NULL,
    template      VARCHAR(100) DEFAULT 'generic',
    status        VARCHAR(20) NOT NULL DEFAULT 'logged',
    error_message TEXT DEFAULT NULL,
    created_at    DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_notif_log_channel (channel),
    INDEX idx_notif_log_status (status)
);
