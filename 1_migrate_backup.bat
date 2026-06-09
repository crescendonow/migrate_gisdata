@echo off
echo ============================================================
echo  Migration Data Pipeline
echo ============================================================
echo.

echo [1/4] Migrating oracle schema (r1-r10 pipe, meter, valve, firehydrant, buffer, bldg)...
python mg1.1_migrate_pg38_oracle_schema.py
if %ERRORLEVEL% neq 0 (
    echo FAILED: mg1.1_migrate_pg38_oracle_schema.py
    pause
    exit /b 1
)

echo.
echo [2/4] Migrating pwa_dma (dma_boundary, dma_boundary_backup)...
python mg1.2_migrate_dma_to_gisdata.py
if %ERRORLEVEL% neq 0 (
    echo FAILED: mg1.2_migrate_dma_to_gisdata.py
    pause
    exit /b 1
)

echo.
echo [3/4] Migrating giswebm_stamp (r1-r10 bl_customer)...
python mg1.3_migrate_giswebm_stamp_to_gisdata.py
if %ERRORLEVEL% neq 0 (
    echo FAILED: mg1.3_migrate_giswebm_stamp_to_gisdata.py
    pause
    exit /b 1
)

echo.
echo [4/4] Migrating collections to MongoDB 81...
python mg1.4_migrate_collection_to_mongodb81.py
if %ERRORLEVEL% neq 0 (
    echo FAILED: mg1.4_migrate_collection_to_mongodb81.py
    pause
    exit /b 1
)

echo.
echo ============================================================
echo  All migrations completed successfully!
echo ============================================================
pause
