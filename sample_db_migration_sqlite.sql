-- ============================================================================
-- SQLite Dynamic Schema & Migration Script for Plant Batching Report
-- Generated from config.yaml | Usage: sqlite3 mock_plant.db < schema_sqlite_generated.sql
-- ============================================================================

-- 1. Create table batching_data if it does not exist
CREATE TABLE IF NOT EXISTS batching_data (
    batch_no INTEGER NOT NULL DEFAULT 0,
    batching_time TEXT NOT NULL DEFAULT '',
    empty_val_1 REAL DEFAULT 0.00,
    wst_bqt_h_1 REAL DEFAULT 0.00,
    qtz REAL DEFAULT 0.00,
    wst_bqt_h_2 REAL DEFAULT 0.00,
    empty_val_2 REAL DEFAULT 0.00,
    an_coal REAL DEFAULT 0.00,
    wst_bqt_h_3 REAL DEFAULT 0.00,
    harfer_cok REAL DEFAULT 0.00,
    wst_bqt_l REAL DEFAULT 0.00,
    wst_fbl REAL DEFAULT 0.00
);

-- 2. Create index on timestamp column for fast shift window queries
CREATE INDEX IF NOT EXISTS IX_batching_data_batching_time ON batching_data (batching_time ASC);

-- 3. (Optional) ALTER TABLE statements when modifying an existing SQLite database:
--    Uncomment any ADD COLUMN or DROP COLUMN statement needed (SQLite 3.35+):
-- ALTER TABLE batching_data ADD COLUMN empty_val_1 REAL DEFAULT 0.00;
-- ALTER TABLE batching_data ADD COLUMN wst_bqt_h_1 REAL DEFAULT 0.00;
-- ALTER TABLE batching_data ADD COLUMN qtz REAL DEFAULT 0.00;
-- ALTER TABLE batching_data ADD COLUMN wst_bqt_h_2 REAL DEFAULT 0.00;
-- ALTER TABLE batching_data ADD COLUMN empty_val_2 REAL DEFAULT 0.00;
-- ALTER TABLE batching_data ADD COLUMN an_coal REAL DEFAULT 0.00;
-- ALTER TABLE batching_data ADD COLUMN wst_bqt_h_3 REAL DEFAULT 0.00;
-- ALTER TABLE batching_data ADD COLUMN harfer_cok REAL DEFAULT 0.00;
-- ALTER TABLE batching_data ADD COLUMN wst_bqt_l REAL DEFAULT 0.00;
-- ALTER TABLE batching_data ADD COLUMN wst_fbl REAL DEFAULT 0.00;
-- ALTER TABLE batching_data DROP COLUMN old_column_name;

-- 4. Insert Sample Verification Records
BEGIN TRANSACTION;
DELETE FROM batching_data WHERE batching_time >= '2026-05-15 06:00:00' AND batching_time < '2026-05-15 07:00:00';
INSERT INTO batching_data (batch_no, batching_time, empty_val_1, wst_bqt_h_1, qtz, wst_bqt_h_2, empty_val_2, an_coal, wst_bqt_h_3, harfer_cok, wst_bqt_l, wst_fbl)
VALUES
    (1, '2026-05-15 06:09:30', 0.00, 701.50, 251.25, 0.00, 0.00, 0.00, 1401.10, 291.40, 651.15, 251.30),
    (2, '2026-05-15 06:17:30', 0.00, 702.50, 252.25, 0.00, 0.00, 0.00, 1402.10, 292.40, 652.15, 252.30),
    (3, '2026-05-15 06:25:30', 0.00, 703.50, 253.25, 0.00, 0.00, 0.00, 1403.10, 293.40, 653.15, 253.30),
    (4, '2026-05-15 06:33:30', 0.00, 704.50, 254.25, 0.00, 0.00, 0.00, 1404.10, 294.40, 654.15, 254.30),
    (5, '2026-05-15 06:41:30', 0.00, 705.50, 255.25, 0.00, 0.00, 0.00, 1405.10, 295.40, 655.15, 255.30);
COMMIT;

SELECT 'Total records in batching_data: ' || COUNT(*) AS status FROM batching_data;
