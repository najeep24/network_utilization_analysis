import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text
import os
import urllib

SERVER   = "localhost"         
DATABASE = "TelecomDW"
CONN_STR = (
    f"mssql+pyodbc://{SERVER}/{DATABASE}"
    f"?driver=ODBC+Driver+17+for+SQL+Server"
    f"&trusted_connection=yes"
)


BASE      = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KPI_CSV   = os.path.join(BASE, "data", "processed", "weekly_kpi_clean.csv")
SITE_CSV  = os.path.join(BASE, "data", "raw", "site_reference.csv")

print("=" * 55)
print("  SCRIPT 2 — LOAD TO SQL SERVER")
print("=" * 55)

## Connect to SQL Server
print("\n  STEP 1 — CONNECT TO SQL SERVER")

engine = create_engine(CONN_STR, fast_executemany=True)

with engine.connect() as conn:
    result = conn.execute(text("SELECT @@VERSION"))
    version = result.fetchone()[0].split("\n")[0]
    print(f"  Connected: {version}")


## Create tables
print("\n  STEP 2 — CREATE TABLES")

DDL = """
-- ── Site dimension ──────────────────────────────────────────
IF OBJECT_ID('dbo.dim_site', 'U') IS NULL
CREATE TABLE dbo.dim_site (
    site_id     NVARCHAR(20)   NOT NULL PRIMARY KEY,
    site_name   NVARCHAR(100)  NOT NULL,
    region      NVARCHAR(100)  NOT NULL,
    vendor      NVARCHAR(50)   NOT NULL,
    latitude    DECIMAL(10,6)  NULL,
    longitude   DECIMAL(10,6)  NULL
);

-- ── Weekly KPI fact table ────────────────────────────────────
IF OBJECT_ID('dbo.fact_weekly_kpi', 'U') IS NULL
CREATE TABLE dbo.fact_weekly_kpi (
    id                  INT IDENTITY(1,1) PRIMARY KEY,
    year                SMALLINT        NOT NULL,
    week_number         TINYINT         NOT NULL,
    week_label          NVARCHAR(10)    NOT NULL,
    cell_name           NVARCHAR(50)    NOT NULL,
    site_id             NVARCHAR(20)    NOT NULL,
    technology          NVARCHAR(5)     NOT NULL,
    region              NVARCHAR(100)   NOT NULL,
    vendor              NVARCHAR(50)    NOT NULL,
    -- Core utilization
    util_peak_bh        DECIMAL(5,2)    NULL,   
    util_avg            DECIMAL(5,2)    NULL,   
    util_max            DECIMAL(5,2)    NULL,   
    threshold           DECIMAL(5,2)    NULL,   
    is_congested        BIT             NOT NULL DEFAULT 0,
    alert_level         NVARCHAR(20)    NULL,
    -- Trend
    wow_growth_pct      DECIMAL(6,2)    NULL,
    util_prev_week      DECIMAL(5,2)    NULL,
    -- Traffic volume
    pdcp_dl_vol_gb_total DECIMAL(12,4)  NULL,
    pdcp_ul_vol_gb_total DECIMAL(12,4)  NULL,
    dl_throughput_avg   DECIMAL(8,3)    NULL,
    ul_throughput_avg   DECIMAL(8,3)    NULL,
    rrc_users_avg       INT             NULL,
    busy_hour           TINYINT         NULL,
    -- 2G specific
    tch_erlang_avg      DECIMAL(8,3)    NULL,
    blocking_rate_avg   DECIMAL(5,2)    NULL,
    ho_success_avg      DECIMAL(5,2)    NULL,
    -- 3G specific
    rtwp_avg            DECIMAL(6,2)    NULL,
    -- 4G specific
    prb_ul_avg          DECIMAL(5,2)    NULL,
    rsrp_avg            DECIMAL(6,2)    NULL,
    sinr_avg            DECIMAL(5,2)    NULL,
    -- Audit
    loaded_at           DATETIME2       DEFAULT GETDATE(),
    CONSTRAINT UQ_cell_week UNIQUE (cell_name, year, week_number)
);

-- ── Congestion alerts (derived) ──────────────────────────────
IF OBJECT_ID('dbo.congestion_alerts', 'U') IS NULL
CREATE TABLE dbo.congestion_alerts (
    id              INT IDENTITY(1,1) PRIMARY KEY,
    week_label      NVARCHAR(10)    NOT NULL,
    cell_name       NVARCHAR(50)    NOT NULL,
    technology      NVARCHAR(5)     NOT NULL,
    region          NVARCHAR(100)   NOT NULL,
    kpi_name        NVARCHAR(50)    NOT NULL,
    util_peak_bh    DECIMAL(5,2)    NOT NULL,
    threshold       DECIMAL(5,2)    NOT NULL,
    breach_pct      DECIMAL(5,2)    NOT NULL,   
    alert_level     NVARCHAR(20)    NOT NULL,
    wow_growth_pct  DECIMAL(6,2)    NULL,
    loaded_at       DATETIME2       DEFAULT GETDATE()
);
"""

with engine.begin() as conn:
    for statement in DDL.split(";\n\n"):
        stmt = statement.strip()
        if stmt:
            conn.execute(text(stmt))

print("  Tables created (or already exist): dim_site, fact_weekly_kpi, congestion_alerts")


## Load dim_site
print("\n  STEP 3 — LOAD DIM_SITE")

df_site = pd.read_csv(SITE_CSV)

# Upsert: delete existing then insert fresh
with engine.begin() as conn:
    conn.execute(text("DELETE FROM dbo.dim_site"))

df_site.to_sql("dim_site", engine, schema="dbo",
               if_exists="append", index=False, chunksize=500)

print(f"  Loaded {len(df_site)} sites")


## Load fact_weekly_kpi

print("\n  STEP 4 — LOAD FACT_WEEKLY_KPI")

df = pd.read_csv(KPI_CSV)

# Pilih kolom yang match ke tabel SQL
SQL_COLS = [
    "year", "week_number", "week_label", "cell_name", "site_id",
    "technology", "region", "vendor",
    "util_peak_bh", "util_avg", "util_max", "threshold",
    "is_congested", "alert_level", "wow_growth_pct", "util_prev_week",
    "pdcp_dl_vol_gb_total", "pdcp_ul_vol_gb_total",
    "dl_throughput_avg", "ul_throughput_avg", "rrc_users_avg", "busy_hour",
    "tch_erlang_avg", "blocking_rate_avg", "ho_success_avg",
    "rtwp_avg", "prb_ul_avg", "rsrp_avg", "sinr_avg",
]
df_load = df[[c for c in SQL_COLS if c in df.columns]].copy()

# Convert types — SQL Server is strict about int/float/bit
df_load["is_congested"] = df_load["is_congested"].astype(int)
# busy_hour: float → Int64 (nullable int) then to_sql sends as integer, not float
if "busy_hour" in df_load.columns:
    df_load["busy_hour"] = pd.to_numeric(df_load["busy_hour"], errors="coerce")\
                             .round(0).astype("Int64")
# rrc_users_avg: same issue
if "rrc_users_avg" in df_load.columns:
    df_load["rrc_users_avg"] = pd.to_numeric(df_load["rrc_users_avg"], errors="coerce")\
                                 .round(0).astype("Int64")

# Replace NaN dengan None (SQL NULL)
df_load = df_load.where(pd.notnull(df_load), None)

# Truncate lalu insert (idempotent — aman dijalankan ulang)
with engine.begin() as conn:
    conn.execute(text("DELETE FROM dbo.fact_weekly_kpi"))

df_load.to_sql("fact_weekly_kpi", engine, schema="dbo",
               if_exists="append", index=False, chunksize=500)

print(f"  Loaded {len(df_load):,} rows")


## Load congestion_alerts (derived from fact_weekly_kpi)
print("\n  STEP 5 — BUILD CONGESTION ALERTS TABLE")

KPI_NAME_MAP = {
    "2G": "TCH Utilization",
    "3G": "CE DL Utilization",
    "4G": "PRB DL Utilization",
}

df_alerts = df[df["is_congested"] == True].copy()
df_alerts["kpi_name"]   = df_alerts["technology"].map(KPI_NAME_MAP)
df_alerts["breach_pct"] = (
    (df_alerts["util_peak_bh"] - df_alerts["threshold"])
    / df_alerts["threshold"] * 100
).round(2)

alert_cols = ["week_label", "cell_name", "technology", "region",
              "kpi_name", "util_peak_bh", "threshold",
              "breach_pct", "alert_level", "wow_growth_pct"]

with engine.begin() as conn:
    conn.execute(text("DELETE FROM dbo.congestion_alerts"))

df_alerts[alert_cols].to_sql(
    "congestion_alerts", engine, schema="dbo",
    if_exists="append", index=False, chunksize=500
)
print(f"  Loaded {len(df_alerts)} alert rows")


## Create Power BI view
print("\n  STEP 6 — CREATE POWER BI VIEW")

VIEW_DDL = """
IF OBJECT_ID('dbo.view_dashboard', 'V') IS NOT NULL
    DROP VIEW dbo.view_dashboard;
"""

VIEW_CREATE = """
CREATE VIEW dbo.view_dashboard AS
SELECT
    f.week_label,
    f.year,
    f.week_number,
    f.cell_name,
    f.site_id,
    s.site_name,
    f.technology,
    f.region,
    f.vendor,
    f.util_peak_bh        AS [Util% Busy Hour],
    f.util_avg            AS [Util% Weekly Avg],
    f.util_max            AS [Util% Max Hour],
    f.threshold           AS [Threshold],
    f.is_congested        AS [Is Congested],
    f.alert_level         AS [Alert Level],
    f.wow_growth_pct      AS [WoW Growth%],
    f.util_prev_week      AS [Prev Week Util%],
    f.pdcp_dl_vol_gb_total AS [DL Volume GB],
    f.pdcp_ul_vol_gb_total AS [UL Volume GB],
    f.dl_throughput_avg   AS [DL Throughput Mbps],
    f.rrc_users_avg       AS [RRC Users Avg],
    f.busy_hour           AS [Busy Hour],
    f.tch_erlang_avg      AS [TCH Erlang (2G)],
    f.blocking_rate_avg   AS [Blocking Rate% (2G)],
    f.ho_success_avg      AS [HO Success% (2G)],
    f.rtwp_avg            AS [RTWP dBm (3G)],
    f.prb_ul_avg          AS [PRB UL% (4G)],
    f.rsrp_avg            AS [RSRP dBm (4G)],
    f.sinr_avg            AS [SINR dB (4G)],
    s.latitude,
    s.longitude
FROM dbo.fact_weekly_kpi f
LEFT JOIN dbo.dim_site s ON f.site_id = s.site_id;
"""

with engine.begin() as conn:
    conn.execute(text(VIEW_DDL))
    conn.execute(text(VIEW_CREATE))

print("  View created: dbo.view_dashboard")


## Verify row counts
print("\n  STEP 7 — VERIFY ROW COUNTS")

checks = [
    ("dbo.dim_site",         "Sites"),
    ("dbo.fact_weekly_kpi",  "Weekly KPI rows"),
    ("dbo.congestion_alerts","Congestion alerts"),
]

with engine.connect() as conn:
    for table, label in checks:
        n = conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()
        print(f"  {label:25s}: {n:,}")

print("\n  Quick QA — top 5 congested cells:")
with engine.connect() as conn:
    result = conn.execute(text("""
        SELECT TOP 5 cell_name, technology, region,
               [Util% Busy Hour], [Alert Level], [WoW Growth%]
        FROM dbo.view_dashboard
        WHERE [Is Congested] = 1
        ORDER BY [Util% Busy Hour] DESC
    """))
    for row in result:
        print(f"  {row[0]:15s} {row[1]:3s}  {row[2]:20s}  util={row[3]}%  {row[4]:15s}  WoW={row[5]}%")

print("\n" + "=" * 55)
print("  SCRIPT 2 COMPLETE — Data is in SQL Server")
print("  Next: open Power BI, connect to view_dashboard")
print("=" * 55)