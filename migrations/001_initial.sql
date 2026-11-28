-- Початкова схема LinkUp (SQLite). ORM-схема: app/models.py
PRAGMA foreign_keys = ON;
CREATE TABLE users (id INTEGER PRIMARY KEY, name VARCHAR(80) NOT NULL, email VARCHAR(255) NOT NULL UNIQUE, password_hash VARCHAR(255) NOT NULL, city VARCHAR(100) NOT NULL DEFAULT '', bio TEXT NOT NULL DEFAULT '', created_at DATETIME NOT NULL);
CREATE INDEX ix_users_email ON users(email);
CREATE TABLE categories (id INTEGER PRIMARY KEY, name VARCHAR(80) NOT NULL UNIQUE);
CREATE TABLE interests (id INTEGER PRIMARY KEY, name VARCHAR(80) NOT NULL UNIQUE);
CREATE TABLE user_interests (user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, interest_id INTEGER NOT NULL REFERENCES interests(id) ON DELETE CASCADE, PRIMARY KEY(user_id, interest_id));
CREATE TABLE activities (id INTEGER PRIMARY KEY, host_id INTEGER NOT NULL REFERENCES users(id), category_id INTEGER NOT NULL REFERENCES categories(id), title VARCHAR(140) NOT NULL, description TEXT NOT NULL DEFAULT '', city VARCHAR(100) NOT NULL, location VARCHAR(160) NOT NULL DEFAULT '', starts_at DATETIME NOT NULL, max_participants INTEGER NOT NULL CHECK(max_participants >= 2), created_at DATETIME NOT NULL);
CREATE INDEX ix_activities_host_id ON activities(host_id);
CREATE INDEX ix_activities_category_id ON activities(category_id);
CREATE INDEX ix_activities_city ON activities(city);
CREATE INDEX ix_activities_starts_at ON activities(starts_at);
CREATE TABLE join_requests (id INTEGER PRIMARY KEY, activity_id INTEGER NOT NULL REFERENCES activities(id) ON DELETE CASCADE, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, status VARCHAR(20) NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','accepted','rejected')), message VARCHAR(500) NOT NULL DEFAULT '', created_at DATETIME NOT NULL, CONSTRAINT uq_request_activity_user UNIQUE(activity_id,user_id));
CREATE INDEX ix_join_requests_activity_id ON join_requests(activity_id);
CREATE INDEX ix_join_requests_user_id ON join_requests(user_id);
