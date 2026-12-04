-- ============================================================================
-- Sample Database Schema & Column Migration Script (SQL Server / SSMS)
-- Target Database: PlantDB | Table: [dbo].[batching_data]
-- ============================================================================
-- Run this script in SQL Server Management Studio (SSMS) or via sqlcmd:
--   sqlcmd -S LOCALHOST\SQLEXPRESS -d PlantDB -E -i sample_db_alter_columns.sql
--
-- What this script covers:
--   1. Fresh table creation ([dbo].[batching_data]) matching config.yaml
--   2. Safe/Idempotent ADD COLUMN examples when adding new columns in config.yaml
--   3. Safe/Idempotent DROP COLUMN template when deleting columns from config.yaml
--   4. Rebuilding the covering index [IX_batching_data_batching_time]
--   5. Sample INSERT rows and verification SELECT query
-- ============================================================================

-- USE [PlantDB];
-- GO

-- ----------------------------------------------------------------------------
-- 1. Create [dbo].[batching_data] if it does not exist yet
-- ----------------------------------------------------------------------------
IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[batching_data]') AND type in (N'U'))
BEGIN
    CREATE TABLE [dbo].[batching_data](
        [batch_no]      [int] NOT NULL,
        [batching_time] [datetime] NOT NULL,
        [empty_val_1]   [decimal](18, 2) NULL DEFAULT 0.00,
        [wst_bqt_h_1]   [decimal](18, 2) NULL DEFAULT 0.00,
        [qtz]           [decimal](18, 2) NULL DEFAULT 0.00,
        [wst_bqt_h_2]   [decimal](18, 2) NULL DEFAULT 0.00,
        [empty_val_2]   [decimal](18, 2) NULL DEFAULT 0.00,
        [an_coal]       [decimal](18, 2) NULL DEFAULT 0.00,
        [wst_bqt_h_3]   [decimal](18, 2) NULL DEFAULT 0.00,
        [harfer_cok]    [decimal](18, 2) NULL DEFAULT 0.00,
        [wst_bqt_l]     [decimal](18, 2) NULL DEFAULT 0.00,
        [wst_fbl]       [decimal](18, 2) NULL DEFAULT 0.00
    ) ON [PRIMARY];
    PRINT 'Created table [dbo].[batching_data].';
END
GO

-- ----------------------------------------------------------------------------
-- 2. Ensure all configured columns from config.yaml exist (Idempotent ADD)
--    Tip: If you add a new column in config.yaml (e.g. `dolomite` or `limestone`),
--    the Python app auto-adds it when `auto_sync_columns: true`, OR you can add
--    a block below and run it manually in SSMS:
-- ----------------------------------------------------------------------------
IF COL_LENGTH('dbo.batching_data', 'empty_val_1') IS NULL
    ALTER TABLE [dbo].[batching_data] ADD [empty_val_1] [decimal](18, 2) NULL DEFAULT 0.00;

IF COL_LENGTH('dbo.batching_data', 'wst_bqt_h_1') IS NULL
    ALTER TABLE [dbo].[batching_data] ADD [wst_bqt_h_1] [decimal](18, 2) NULL DEFAULT 0.00;

IF COL_LENGTH('dbo.batching_data', 'qtz') IS NULL
    ALTER TABLE [dbo].[batching_data] ADD [qtz] [decimal](18, 2) NULL DEFAULT 0.00;

IF COL_LENGTH('dbo.batching_data', 'wst_bqt_h_2') IS NULL
    ALTER TABLE [dbo].[batching_data] ADD [wst_bqt_h_2] [decimal](18, 2) NULL DEFAULT 0.00;

IF COL_LENGTH('dbo.batching_data', 'empty_val_2') IS NULL
    ALTER TABLE [dbo].[batching_data] ADD [empty_val_2] [decimal](18, 2) NULL DEFAULT 0.00;

IF COL_LENGTH('dbo.batching_data', 'an_coal') IS NULL
    ALTER TABLE [dbo].[batching_data] ADD [an_coal] [decimal](18, 2) NULL DEFAULT 0.00;

IF COL_LENGTH('dbo.batching_data', 'wst_bqt_h_3') IS NULL
    ALTER TABLE [dbo].[batching_data] ADD [wst_bqt_h_3] [decimal](18, 2) NULL DEFAULT 0.00;

IF COL_LENGTH('dbo.batching_data', 'harfer_cok') IS NULL
    ALTER TABLE [dbo].[batching_data] ADD [harfer_cok] [decimal](18, 2) NULL DEFAULT 0.00;

IF COL_LENGTH('dbo.batching_data', 'wst_bqt_l') IS NULL
    ALTER TABLE [dbo].[batching_data] ADD [wst_bqt_l] [decimal](18, 2) NULL DEFAULT 0.00;

IF COL_LENGTH('dbo.batching_data', 'wst_fbl') IS NULL
    ALTER TABLE [dbo].[batching_data] ADD [wst_fbl] [decimal](18, 2) NULL DEFAULT 0.00;

-- EXAMPLE: Uncomment below if you add a new column (e.g., `dolomite`) to config.yaml:
/*
IF COL_LENGTH('dbo.batching_data', 'dolomite') IS NULL
BEGIN
    ALTER TABLE [dbo].[batching_data] ADD [dolomite] [decimal](18, 2) NULL DEFAULT 0.00;
    PRINT 'Added new column [dolomite] to [dbo].[batching_data].';
END
*/
GO

-- ----------------------------------------------------------------------------
-- 3. EXAMPLE: Dropping a column deleted from config.yaml
--    (Uncomment and replace 'empty_val_2' with the column name you want to drop)
-- ----------------------------------------------------------------------------
/*
IF EXISTS (SELECT * FROM sys.indexes WHERE name = N'IX_batching_data_batching_time' AND object_id = OBJECT_ID(N'[dbo].[batching_data]'))
    DROP INDEX [IX_batching_data_batching_time] ON [dbo].[batching_data];
GO

IF COL_LENGTH('dbo.batching_data', 'empty_val_2') IS NOT NULL
BEGIN
    DECLARE @DefaultConstraintName nvarchar(200);
    SELECT @DefaultConstraintName = dc.name
    FROM sys.default_constraints dc
    INNER JOIN sys.columns c ON dc.parent_object_id = c.object_id AND dc.parent_column_id = c.column_id
    WHERE dc.parent_object_id = OBJECT_ID(N'[dbo].[batching_data]') AND c.name = N'empty_val_2';

    IF @DefaultConstraintName IS NOT NULL
        EXEC('ALTER TABLE [dbo].[batching_data] DROP CONSTRAINT [' + @DefaultConstraintName + ']');

    ALTER TABLE [dbo].[batching_data] DROP COLUMN [empty_val_2];
    PRINT 'Dropped column [empty_val_2] from [dbo].[batching_data].';
END
GO
*/

-- ----------------------------------------------------------------------------
-- 4. Rebuild / Ensure Non-Clustered Covering Index for Shift Queries
-- ----------------------------------------------------------------------------
IF EXISTS (SELECT * FROM sys.indexes WHERE name = N'IX_batching_data_batching_time' AND object_id = OBJECT_ID(N'[dbo].[batching_data]'))
    DROP INDEX [IX_batching_data_batching_time] ON [dbo].[batching_data];
GO

CREATE NONCLUSTERED INDEX [IX_batching_data_batching_time]
    ON [dbo].[batching_data] ([batching_time] ASC)
    INCLUDE ([batch_no], [empty_val_1], [wst_bqt_h_1], [qtz], [wst_bqt_h_2], [empty_val_2], [an_coal], [wst_bqt_h_3], [harfer_cok], [wst_bqt_l], [wst_fbl]);
GO

-- ----------------------------------------------------------------------------
-- 5. Insert Sample Batch Data & Verify
-- ----------------------------------------------------------------------------
DELETE FROM [dbo].[batching_data]
WHERE [batching_time] >= '2026-05-15 06:00:00' AND [batching_time] < '2026-05-15 07:00:00';
GO

INSERT INTO [dbo].[batching_data]
    ([batch_no], [batching_time], [empty_val_1], [wst_bqt_h_1], [qtz], [wst_bqt_h_2], [empty_val_2], [an_coal], [wst_bqt_h_3], [harfer_cok], [wst_bqt_l], [wst_fbl])
VALUES
    (1, '2026-05-15 06:09:46', 0.00, 705.20, 277.94, 0.00, 0.00, 0.00, 1412.76, 293.35, 658.50, 259.63),
    (2, '2026-05-15 06:18:11', 0.00, 697.49, 251.93, 0.00, 0.00, 0.00, 1398.03, 289.85, 649.20, 250.17),
    (3, '2026-05-15 06:25:31', 0.00, 701.23, 248.19, 0.00, 0.00, 0.00, 1401.69, 291.60, 650.80, 250.55),
    (4, '2026-05-15 06:33:01', 0.00, 703.14, 255.59, 0.00, 0.00, 0.00, 1399.79, 291.45, 649.04, 252.08),
    (5, '2026-05-15 06:40:19', 0.00, 697.49, 247.88, 0.00, 0.00, 0.00, 1398.03, 285.80, 649.27, 248.26);
GO

SELECT TOP 10 * FROM [dbo].[batching_data] ORDER BY [batching_time] DESC;
GO
