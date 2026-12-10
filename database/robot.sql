-- --------------------------------------------------------
-- Host:                         127.0.0.1
-- Server version:               8.4.3 - MySQL Community Server - GPL
-- Server OS:                    Win64
-- HeidiSQL Version:             12.8.0.6908
-- --------------------------------------------------------

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET NAMES utf8 */;
/*!50503 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;


-- Dumping database structure for api_robot
CREATE DATABASE IF NOT EXISTS `api_robot` /*!40100 DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci */ /*!80016 DEFAULT ENCRYPTION='N' */;
USE `api_robot`;

-- Dumping structure for table api_robot.admins
CREATE TABLE IF NOT EXISTS `admins` (
  `id` int NOT NULL AUTO_INCREMENT,
  `username` varchar(128) NOT NULL,
  `password_hash` varchar(255) NOT NULL,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_admins_username` (`username`)
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Dumping data for table api_robot.admins: ~1 rows (approximately)
INSERT INTO `admins` (`id`, `username`, `password_hash`, `created_at`) VALUES
	(2, 'admin2', 'scrypt:32768:8:1$AreDkxr03UmdiKqw$0c091eb7a162b572199de610c53c293b024609bbd86b0a34f9734f1c063a106401cc574e5f72a8783ab0ad4c041754c7cfdd87a6c2faf41a05f8ab4971ef956b', '2026-12-10 01:12:34');

-- Dumping structure for table api_robot.fire_history
CREATE TABLE IF NOT EXISTS `fire_history` (
  `id` int NOT NULL AUTO_INCREMENT,
  `tanggal` varchar(10) NOT NULL,
  `waktu` varchar(8) NOT NULL,
  `gambar_path` varchar(255) NOT NULL,
  `besaran_api` float NOT NULL,
  `created_at` timestamp NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=10 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Dumping data for table api_robot.fire_history: ~9 rows (approximately)
INSERT INTO `fire_history` (`id`, `tanggal`, `waktu`, `gambar_path`, `besaran_api`, `created_at`) VALUES
	(1, '2026-11-26', '00:07:44', '/static/captures/fire_20261126_000744_909.jpg', 2.34, '2026-12-10 01:29:23'),
	(2, '2026-11-26', '00:08:15', '/static/captures/fire_20261126_000815_368.jpg', 12.76, '2026-12-10 01:29:23'),
	(3, '2026-11-26', '00:18:18', '/static/captures/fire_20261126_001818_414.jpg', 3.1, '2026-12-10 01:29:23'),
	(4, '2026-11-26', '00:20:40', '/static/captures/fire_20261126_002040_253.jpg', 0.96, '2026-12-10 01:29:23'),
	(5, '2026-11-26', '00:22:12', '/static/captures/fire_20261126_002212_800.jpg', 1.01, '2026-12-10 01:29:23'),
	(6, '2026-12-10', '10:02:32', '/static/captures/fire_20261210_100232_161.jpg', 5.47, '2026-12-10 03:02:32'),
	(7, '2026-12-10', '10:37:21', '/static/captures/fire_20261210_103721_358.jpg', 2.44, '2026-12-10 03:37:21'),
	(8, '2026-12-10', '10:38:02', '/static/captures/fire_20261210_103802_271.jpg', 0.97, '2026-12-10 03:38:02'),
	(9, '2026-12-10', '10:41:05', '/static/captures/fire_20261210_104105_718.jpg', 17.42, '2026-12-10 03:41:05');

/*!40103 SET TIME_ZONE=IFNULL(@OLD_TIME_ZONE, 'system') */;
/*!40101 SET SQL_MODE=IFNULL(@OLD_SQL_MODE, '') */;
/*!40014 SET FOREIGN_KEY_CHECKS=IFNULL(@OLD_FOREIGN_KEY_CHECKS, 1) */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40111 SET SQL_NOTES=IFNULL(@OLD_SQL_NOTES, 1) */;
