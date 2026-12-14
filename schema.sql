-- Run once. Tables are created automatically when the app starts.
CREATE DATABASE IF NOT EXISTS novaai CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'novaai'@'localhost' IDENTIFIED BY 'mysql1234';
GRANT ALL PRIVILEGES ON novaai.* TO 'novaai'@'localhost';
