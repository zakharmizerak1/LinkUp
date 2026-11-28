-- Безпечний адмін-доступ та відкликання старих токенів.
-- Застосовується автоматично під час старту app.main і є безпечним для старих linkup.db.
ALTER TABLE users ADD COLUMN role VARCHAR(20) NOT NULL DEFAULT 'user';
ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0;
