-- ============================================================================
-- SQL Server (T-SQL) Dynamic Schema & Migration Script for Plant Batching Report
-- Generated from config.yaml | Target Database: [PlantDB]
-- ============================================================================
-- USE [PlantDB];
-- GO

-- 1. Create table [dbo].[batching_data] if it does not exist
IF NOT EXISTS (SELECT * FROM sys.objects WHERE object_id = OBJECT_ID(N'[dbo].[batching_data]') AND type in (N'U'))
BEGIN
    CREATE TABLE [dbo].[batching_data](
        [batch_no] [int] NOT NULL,
        [batching_time] [datetime] NOT NULL,
        [empty_val_1] [decimal](18, 2) NULL DEFAULT 0.00,
        [wst_bqt_h_1] [decimal](18, 2) NULL DEFAULT 0.00,
        [qtz] [decimal](18, 2) NULL DEFAULT 0.00,
        [wst_bqt_h_2] [decimal](18, 2) NULL DEFAULT 0.00,
        [empty_val_2] [decimal](18, 2) NULL DEFAULT 0.00,
        [an_coal] [decimal](18, 2) NULL DEFAULT 0.00,
        [wst_bqt_h_3] [decimal](18, 2) NULL DEFAULT 0.00,
        [harfer_cok] [decimal](18, 2) NULL DEFAULT 0.00,
        [wst_bqt_l] [decimal](18, 2) NULL DEFAULT 0.00,
        [wst_fbl] [decimal](18, 2) NULL DEFAULT 0.00
    ) ON [PRIMARY];
END
GO

-- 2. Add any newly configured columns from config.yaml (Idempotent / Safe on existing data)
IF COL_LENGTH('dbo.batching_data', 'empty_val_1') IS NULL
BEGIN
    ALTER TABLE [dbo].[batching_data] ADD [empty_val_1] [decimal](18, 2) NULL DEFAULT 0.00;
    PRINT 'Added column [empty_val_1] to [dbo].[batching_data]';
END
IF COL_LENGTH('dbo.batching_data', 'wst_bqt_h_1') IS NULL
BEGIN
    ALTER TABLE [dbo].[batching_data] ADD [wst_bqt_h_1] [decimal](18, 2) NULL DEFAULT 0.00;
    PRINT 'Added column [wst_bqt_h_1] to [dbo].[batching_data]';
END
IF COL_LENGTH('dbo.batching_data', 'qtz') IS NULL
BEGIN
    ALTER TABLE [dbo].[batching_data] ADD [qtz] [decimal](18, 2) NULL DEFAULT 0.00;
    PRINT 'Added column [qtz] to [dbo].[batching_data]';
END
IF COL_LENGTH('dbo.batching_data', 'wst_bqt_h_2') IS NULL
BEGIN
    ALTER TABLE [dbo].[batching_data] ADD [wst_bqt_h_2] [decimal](18, 2) NULL DEFAULT 0.00;
    PRINT 'Added column [wst_bqt_h_2] to [dbo].[batching_data]';
END
IF COL_LENGTH('dbo.batching_data', 'empty_val_2') IS NULL
BEGIN
    ALTER TABLE [dbo].[batching_data] ADD [empty_val_2] [decimal](18, 2) NULL DEFAULT 0.00;
    PRINT 'Added column [empty_val_2] to [dbo].[batching_data]';
END
IF COL_LENGTH('dbo.batching_data', 'an_coal') IS NULL
BEGIN
    ALTER TABLE [dbo].[batching_data] ADD [an_coal] [decimal](18, 2) NULL DEFAULT 0.00;
    PRINT 'Added column [an_coal] to [dbo].[batching_data]';
END
IF COL_LENGTH('dbo.batching_data', 'wst_bqt_h_3') IS NULL
BEGIN
    ALTER TABLE [dbo].[batching_data] ADD [wst_bqt_h_3] [decimal](18, 2) NULL DEFAULT 0.00;
    PRINT 'Added column [wst_bqt_h_3] to [dbo].[batching_data]';
END
IF COL_LENGTH('dbo.batching_data', 'harfer_cok') IS NULL
BEGIN
    ALTER TABLE [dbo].[batching_data] ADD [harfer_cok] [decimal](18, 2) NULL DEFAULT 0.00;
    PRINT 'Added column [harfer_cok] to [dbo].[batching_data]';
END
IF COL_LENGTH('dbo.batching_data', 'wst_bqt_l') IS NULL
BEGIN
    ALTER TABLE [dbo].[batching_data] ADD [wst_bqt_l] [decimal](18, 2) NULL DEFAULT 0.00;
    PRINT 'Added column [wst_bqt_l] to [dbo].[batching_data]';
END
IF COL_LENGTH('dbo.batching_data', 'wst_fbl') IS NULL
BEGIN
    ALTER TABLE [dbo].[batching_data] ADD [wst_fbl] [decimal](18, 2) NULL DEFAULT 0.00;
    PRINT 'Added column [wst_fbl] to [dbo].[batching_data]';
END
GO

-- 3. (Optional) Drop columns that were removed from config.yaml
-- Example template to drop a deleted column (replace 'old_column_name' and uncomment):
/*
IF EXISTS (SELECT * FROM sys.indexes WHERE name = N'IX_batching_data_batching_time' AND object_id = OBJECT_ID(N'[dbo].[batching_data]'))
    DROP INDEX [IX_batching_data_batching_time] ON [dbo].[batching_data];
IF COL_LENGTH('dbo.batching_data', 'old_column_name') IS NOT NULL
BEGIN
    DECLARE @df nvarchar(200);
    SELECT @df = dc.name FROM sys.default_constraints dc
    INNER JOIN sys.columns c ON dc.parent_object_id = c.object_id AND dc.parent_column_id = c.column_id
    WHERE dc.parent_object_id = OBJECT_ID(N'[dbo].[batching_data]') AND c.name = N'old_column_name';
    IF @df IS NOT NULL EXEC('ALTER TABLE [dbo].[batching_data] DROP CONSTRAINT [' + @df + ']');
    ALTER TABLE [dbo].[batching_data] DROP COLUMN [old_column_name];
END
*/

-- 4. Rebuild / Ensure Covering Index matches current configured columns
IF EXISTS (SELECT * FROM sys.indexes WHERE name = N'IX_batching_data_batching_time' AND object_id = OBJECT_ID(N'[dbo].[batching_data]'))
    DROP INDEX [IX_batching_data_batching_time] ON [dbo].[batching_data];
GO
CREATE NONCLUSTERED INDEX [IX_batching_data_batching_time]
    ON [dbo].[batching_data] ([batching_time] ASC)
    INCLUDE ([batch_no], [empty_val_1], [wst_bqt_h_1], [qtz], [wst_bqt_h_2], [empty_val_2], [an_coal], [wst_bqt_h_3], [harfer_cok], [wst_bqt_l], [wst_fbl]);
GO

-- 5. Insert Sample Verification Records
DELETE FROM [dbo].[batching_data] WHERE [batching_time] >= '2026-05-15 06:00:00' AND [batching_time] < '2026-05-15 07:00:00';
GO
INSERT INTO [dbo].[batching_data] ([batch_no], [batching_time], [empty_val_1], [wst_bqt_h_1], [qtz], [wst_bqt_h_2], [empty_val_2], [an_coal], [wst_bqt_h_3], [harfer_cok], [wst_bqt_l], [wst_fbl])
VALUES
    (1, '2026-05-15 06:09:30', 0.00, 701.50, 251.25, 0.00, 0.00, 0.00, 1401.10, 291.40, 651.15, 251.30),
    (2, '2026-05-15 06:17:30', 0.00, 702.50, 252.25, 0.00, 0.00, 0.00, 1402.10, 292.40, 652.15, 252.30),
    (3, '2026-05-15 06:25:30', 0.00, 703.50, 253.25, 0.00, 0.00, 0.00, 1403.10, 293.40, 653.15, 253.30),
    (4, '2026-05-15 06:33:30', 0.00, 704.50, 254.25, 0.00, 0.00, 0.00, 1404.10, 294.40, 654.15, 254.30),
    (5, '2026-05-15 06:41:30', 0.00, 705.50, 255.25, 0.00, 0.00, 0.00, 1405.10, 295.40, 655.15, 255.30);
GO

SELECT TOP 10 * FROM [dbo].[batching_data] ORDER BY [batching_time] DESC;
GO
