-- ============================================================
-- CAL-e Wrocław – schemat bazy danych
-- MySQL 5.7+ / MariaDB 10.4+
-- ============================================================

CREATE DATABASE IF NOT EXISTS cal_app
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE cal_app;

-- ------------------------------------------------------------
-- CAL-e
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS cale (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nazwa VARCHAR(100) NOT NULL UNIQUE,
    osiedle VARCHAR(100),
    adres VARCHAR(255),
    facebook_url VARCHAR(255),
    www_url VARCHAR(255),
    data_utworzenia TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ------------------------------------------------------------
-- Wydarzenia
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS wydarzenia (
    id INT AUTO_INCREMENT PRIMARY KEY,
    cal_id INT NOT NULL,
    tytul VARCHAR(255) NOT NULL,
    opis TEXT,
    kategoria VARCHAR(50),
    dzien_tygodnia VARCHAR(20),
    godzina_startu TIME,
    godzina_konca TIME,
    zrodlo_url VARCHAR(500),
    tydzien_od DATE,
    tydzien_do DATE,
    data_start DATE NULL,          -- dla wydarzeń jednorazowych (NULL = cykliczne)
    data_scrapowania TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    UNIQUE KEY uniq_wydarzenie (cal_id, tytul, dzien_tygodnia, godzina_startu),
    INDEX idx_kategoria (kategoria),
    INDEX idx_dzien (dzien_tygodnia),
    INDEX idx_data_start (data_start),

    CONSTRAINT fk_wydarzenia_cal
        FOREIGN KEY (cal_id) REFERENCES cale(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;