# Migration Data Pipeline

A robust, high-performance data migration pipeline designed to move large-scale GIS and infrastructure data from legacy systems to modern PostgreSQL and MongoDB environments. Optimized for Windows Server 2025.

## 🚀 Overview

This project provides an automated ETL (Extract, Transform, Load) pipeline for migrating PWA (Provincial Waterworks Authority) GIS data. It handles multi-source data extraction, batch processing, and idempotent loading strategies to ensure data integrity and system reliability.

### Key Features
*   **High Performance:** Utilizes batch processing and optimized database drivers for high-speed data transfer.
*   **Idempotent Execution:** All scripts follow the "Truncate-then-Insert" pattern, allowing safe re-runs.
*   **Multi-Database Support:** Migrates data from PostgreSQL 9.4, Oracle (CIS3), and Legacy MongoDB to PostgreSQL 16 and MongoDB 8.1.
*   **Automated Pipeline:** Orchestrated via Windows Batch files with robust error handling and logging.

## 🛠️ Technology Stack

*   **Language:** Python 3.x
*   **Orchestration:** Windows Batch (.bat)
*   **Databases:** PostgreSQL (9.4 & 16), MongoDB (Legacy & 8.1), Oracle
*   **Libraries:** `psycopg2`, `pymongo`, `configparser`

## 📂 Project Structure

```text
migrate_data/
├── 1_migrate_backup.bat       # Main entry point for the migration pipeline
├── mg1.1_migrate_...py        # Oracle schema migration script
├── mg1.2_migrate_...py        # DMA boundary migration script
├── mg1.3_migrate_...py        # Customer data migration script
├── mg1.4_migrate_...py        # MongoDB collection cloning script
├── config/
│   ├── config.ini             # Centralized configuration (credentials, paths)
│   └── ...
├── .docs/                     # Detailed technical documentation
│   ├── architecture.md        # System architecture and design
│   ├── data-models.md         # Schema and collection details
│   └── rules.md               # Coding standards and style guide
└── logs/                      # Execution logs
```

## 🚀 Quick Start

### 1. Prerequisites
*   Python 3.10+ installed.
*   PostgreSQL and MongoDB clients installed on the host machine.
*   Access to source and target network zones.

### 2. Configuration
Update the `config/config.ini` with your database credentials and connection strings.

### 3. Execution
Run the main migration pipeline:
```powershell
.\1_migrate_backup.bat
```

## 📖 Documentation
For more detailed information, please refer to the documents in the `.docs` folder:
*   [System Architecture](.docs/architecture.md)
*   [Data Models & Flows](.docs/data-models.md)
*   [Coding Rules](.docs/rules.md)

## ⚖️ License
This project is for internal use only. All rights reserved.
