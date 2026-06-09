# Coding Standards and Style Guide for AI Agents

This document defines the mandatory coding rules and style guidelines for maintaining and extending the Migration Data Pipeline codebase. All AI agents and developers must adhere to these rules.

## 1. General Principles
*   **Idempotency:** All migration scripts must be re-runnable without manual intervention. Use the "Truncate-then-Insert" pattern.
*   **Performance:** Always use batch processing for data movement (default: 5,000 - 10,000 records).
*   **Reliability:** Every script must return a non-zero exit code on failure to ensure the Batch Pipeline (`.bat`) stops immediately.

## 2. Python Coding Style
*   **Naming Conventions:** Follow PEP 8. Use `snake_case` for functions and variables, and `UPPER_CASE` for constants.
*   **Docstrings:** Every file and function must include a docstring explaining its purpose, arguments, and return values.
*   **Type Hinting:** Use type hints for function signatures where possible to improve readability and IDE support.
*   **Imports:** Group imports in the following order: Standard library, third-party libraries, and local modules.

## 3. Configuration and Logging
*   **Centralized Config:** Never hardcode credentials. Always use `config/config.ini` via `configparser`.
*   **Standard Logging:** Utilize the project's centralized logger from `config.logger_config`. Do not use `print()` for production logs.
*   **Sensitive Data:** Never log passwords or connection strings.

## 4. Database Practices (PostgreSQL & MongoDB)
*   **PostgreSQL:**
    *   Use `psycopg2.extras.execute_values` for high-speed batch inserts.
    *   Perform `TRUNCATE TABLE ... RESTART IDENTITY` before loading data.
    *   Create or rebuild indexes *after* the data load is complete for optimal performance.
*   **MongoDB:**
    *   Use `insert_many()` for batch inserts.
    *   Handle URI cleaning to remove unsupported parameters (e.g., Studio 3T specific params).
    *   Verify connectivity with a `ping` command before starting the migration.

## 5. Error Handling and Validation
*   **Explicit Failures:** Use `sys.exit(1)` or raise meaningful exceptions when critical errors occur.
*   **Data Validation:** Always log the source count vs. target count after migration to verify data integrity.
*   **Try-Except Blocks:** Wrap database operations in try-except blocks to ensure connections are closed properly in the `finally` clause.

## 6. Batch File Integration
*   **Echo and Feedback:** Use `echo` to provide progress updates in the console.
*   **Error Checking:** Always check `%ERRORLEVEL%` after every command and exit the batch if it is not `0`.
*   **Pause on Failure:** Include a `pause` command in the error handling section of the batch file to allow operators to read the error message.
