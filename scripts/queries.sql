USE TelecomDW;
GO


-- A1. Row count per tabel
SELECT 'dim_site'          AS tabel, COUNT(*) AS jumlah_baris FROM dbo.dim_site
UNION ALL
SELECT 'fact_weekly_kpi',             COUNT(*) FROM dbo.fact_weekly_kpi
UNION ALL
SELECT 'congestion_alerts',           COUNT(*) FROM dbo.congestion_alerts;


-- A2. Cek distribusi per teknologi
SELECT
    technology,
    COUNT(DISTINCT cell_name)  AS total_cells,
    COUNT(*)                   AS total_rows,
    ROUND(AVG([Util% Busy Hour]), 1) AS avg_util_pct,
    ROUND(MAX([Util% Busy Hour]), 1) AS max_util_pct,
    SUM([Is Congested])        AS congested_rows
FROM dbo.view_dashboard
GROUP BY technology
ORDER BY technology;


-- A3. Cek minggu tersedia
SELECT DISTINCT week_label, week_number
FROM dbo.fact_weekly_kpi
ORDER BY week_number;


-- A4. Cek congested cells
SELECT DISTINCT cell_name, technology, region
FROM dbo.congestion_alerts
ORDER BY technology, cell_name;



-- B1. Weekly trend per teknologi
SELECT
    week_label,
    technology,
    ROUND(AVG([Util% Busy Hour]), 2)  AS avg_util_bh,
    ROUND(MAX([Util% Busy Hour]), 2)  AS max_util_bh,
    SUM([Is Congested])               AS congested_count,
    ROUND(AVG([WoW Growth%]), 2)      AS avg_wow_growth
FROM dbo.view_dashboard
GROUP BY week_label, technology
ORDER BY week_label, technology;


-- B2. Top 10 congested cells — minggu terakhir
SELECT TOP 10
    cell_name,
    technology,
    region,
    week_label,
    [Util% Busy Hour]     AS util_peak_bh,
    [Alert Level],
    [WoW Growth%],
    [Busy Hour]
FROM dbo.view_dashboard
WHERE week_label = (SELECT MAX(week_label) FROM dbo.fact_weekly_kpi)
ORDER BY [Util% Busy Hour] DESC;


-- B3. Heatmap data — region × week (rata-rata utilization)
SELECT
    week_label,
    region,
    technology,
    ROUND(AVG([Util% Busy Hour]), 1) AS avg_util_pct,
    COUNT(DISTINCT cell_name)        AS cell_count,
    SUM([Is Congested])              AS congested_cells
FROM dbo.view_dashboard
GROUP BY week_label, region, technology
ORDER BY week_label, region, technology;


-- B4. Congestion alert summary dengan tren
SELECT
    ca.week_label,
    ca.cell_name,
    ca.technology,
    ca.region,
    ca.kpi_name,
    ca.util_peak_bh,
    ca.threshold,
    ca.breach_pct,
    ca.alert_level,
    ca.wow_growth_pct,
    -- Berapa minggu berturut-turut cell ini congested?
    COUNT(*) OVER (
        PARTITION BY ca.cell_name
        ORDER BY ca.week_label
        ROWS UNBOUNDED PRECEDING
    ) AS consecutive_congested_weeks
FROM dbo.congestion_alerts ca
ORDER BY ca.week_label, ca.util_peak_bh DESC;


-- B5. Traffic volume trend (4G saja)
SELECT
    week_label,
    SUM([DL Volume GB])           AS total_dl_gb,
    SUM([UL Volume GB])           AS total_ul_gb,
    ROUND(AVG([DL Throughput Mbps]), 2) AS avg_dl_throughput,
    SUM([RRC Users Avg])          AS total_rrc_users
FROM dbo.view_dashboard
WHERE technology = '4G'
GROUP BY week_label
ORDER BY week_label;


-- B6. WoW growth leaders (siapa yang paling cepat tumbuh?)
SELECT TOP 15
    cell_name,
    technology,
    region,
    week_label,
    [Util% Busy Hour]   AS current_util,
    [Prev Week Util%]   AS prev_util,
    [WoW Growth%]       AS wow_growth,
    -- Proyeksi: kalau growth rate ini terus, kapan breach 80%?
    CASE
        WHEN [WoW Growth%] > 0 AND [Util% Busy Hour] < 80
        THEN CEILING(
            LOG(80.0 / NULLIF([Util% Busy Hour], 0))
            / LOG(1 + [WoW Growth%] / 100)
        )
        ELSE NULL
    END AS weeks_until_congestion
FROM dbo.view_dashboard
WHERE week_label = (SELECT MAX(week_label) FROM dbo.fact_weekly_kpi)
  AND [WoW Growth%] IS NOT NULL
ORDER BY [WoW Growth%] DESC;


-- B7. Busy hour distribution — jam berapa paling sering ramai?
SELECT
    technology,
    [Busy Hour]           AS busy_hour,
    COUNT(*)              AS cell_week_count,
    ROUND(AVG([Util% Busy Hour]), 1) AS avg_util_at_bh
FROM dbo.view_dashboard
GROUP BY technology, [Busy Hour]
ORDER BY technology, [Busy Hour];


-- B8. Network health score per region (untuk executive dashboard)
SELECT
    region,
    COUNT(DISTINCT cell_name)                        AS total_cells,
    ROUND(AVG([Util% Busy Hour]), 1)                 AS avg_util,
    SUM([Is Congested])                              AS congested_cell_weeks,
    ROUND(
        100.0 - (SUM([Is Congested]) * 100.0 / COUNT(*))
    , 1)                                             AS health_score_pct,
    CASE
        WHEN AVG([Util% Busy Hour]) < 60  THEN 'Healthy'
        WHEN AVG([Util% Busy Hour]) < 80  THEN 'Monitor'
        ELSE 'Action Required'
    END                                              AS region_status
FROM dbo.view_dashboard
WHERE week_label = (SELECT MAX(week_label) FROM dbo.fact_weekly_kpi)
GROUP BY region
ORDER BY avg_util DESC;
