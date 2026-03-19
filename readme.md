# Telecom Network Utilization Analysis
### Weekly Performance Report — 2G / 3G / 4G LTE

End-to-end data analytics project yang mensimulasikan pipeline pelaporan utilisasi jaringan mingguan operator telekomunikasi.

---

## Project Overview

| Item | Detail |
|------|--------|
| Periode | Jan – Mar 2024 (13 minggu) |
| Cells | 60 cells (20 per teknologi) |
| Teknologi | 2G (GSM), 3G (WCDMA), 4G (LTE) |
| Raw rows | 131,040 (hourly per cell) |
| Area | Jakarta Metropolitan (Jabodetabek) |

**Key findings:** 4 cells 4G di cluster Bekasi & Tangerang breach threshold 80% selama 8+ minggu berturut-turut. WoW growth rata-rata +0.58%/minggu (≈35% annualized).

---

## File Structure

```
telecom-network-utilization/
│
├── data/
│   ├── raw/
│   │   ├── network_counters_raw.csv    # Raw hourly PM counter (131,040 rows)
│   │   └── site_reference.csv          # Site metadata
│   └── output/
│       └── weekly_kpi_clean.csv        # ETL output → SQL Server
│
├── clean_transform.ipynb               # EDA, cleaning, aggregation, export
├── load_to_sql.py                      # Load ke SQL Server + buat view Power BI
└── queries.sql                         # Verifikasi & analytic queries
```

---

## Pipeline

```
network_counters_raw.csv
        ↓
clean_transform.ipynb       → weekly_kpi_clean.csv
        ↓
load_to_sql.py              → SQL Server (fact_weekly_kpi, view_dashboard)
        ↓
queries.sql                 → Verifikasi + Power BI
```

---

## Cara Menjalankan

### Prerequisites

```bash
pip install pandas numpy matplotlib seaborn sqlalchemy pyodbc openpyxl
# + ODBC Driver 17 for SQL Server
```

### Step 1 — Clean & Transform

Buka dan jalankan `clean_transform.ipynb` sel per sel:

| Cell | Yang dilakukan |
|------|----------------|
| 1 | Load raw CSV |
| 2 | Data overview & missing value heatmap |
| 3 | Validate & flag bad rows |
| 4 | Fill missing (median per cell) & clip outliers |
| 5 | Busy hour detection |
| 6 | Weekly aggregation |
| 7 | Congestion flags & alert level |
| 8 | Week-over-Week growth |
| 9 | Export `weekly_kpi_clean.csv` |

Output: `data/output/weekly_kpi_clean.csv` — 780 rows, 29 columns.

### Step 2 — Load ke SQL Server

Edit connection string di `load_to_sql.py`:

```python
SERVER   = "localhost"       # sesuaikan dengan SQL Server kamu
DATABASE = "TelecomDW"
```

```bash
python load_to_sql.py
```

Tabel yang dibuat:

| Tabel / View | Rows | Deskripsi |
|-------------|------|-----------|
| `dbo.dim_site` | 20 | Site reference |
| `dbo.fact_weekly_kpi` | 780 | Weekly KPI per cell |
| `dbo.congestion_alerts` | ~47 | Cells breach threshold |
| `dbo.view_dashboard` | 780 | Source view untuk Power BI |

### Step 3 — Verifikasi & Query

Jalankan `queries.sql` di SSMS:
- **Section A** — verifikasi row counts & data integrity
- **Section B** — analytic queries (trend, top congested, WoW growth leaders, region health)

### Step 4 — Power BI

Get Data → SQL Server → pilih `dbo.view_dashboard` dan `dbo.congestion_alerts`.

---

## Metodologi

**Busy hour, bukan average.** Untuk setiap cell × hari, cari jam dengan utilisasi tertinggi. Rata-rata daily busy hour values tersebut sepanjang minggu = KPI yang dilaporkan. Standar industri telekomunikasi — dimensioning selalu berdasarkan peak, bukan rata-rata.

**Idempotent pipeline.** Load menggunakan `DELETE` + `INSERT` (bukan append). Pipeline aman dijalankan ulang kapanpun tanpa duplikasi data.

**Congestion threshold.** Busy hour utilization >80% = `Watch`. Berlaku untuk ketiga teknologi dengan primary KPI masing-masing: TCH Util% (2G), CE DL Util% (3G), PRB DL Util% (4G).

---

## Tentang Dataset

Data bersifat sintetis (generated via Python) karena PM Counter operator bersifat confidential. Pola yang digunakan berbasis fakta:

- Busy hour pattern jam 19:00–21:00 — sesuai perilaku pengguna seluler Indonesia
- Weekend factor -28% — user beralih ke WiFi
- Growth rate +0.58%/minggu — konsisten dengan benchmark GSMA SEA (25–35%/tahun)
- KPI antar kolom saling konsisten — PRB tinggi → throughput turun, user count naik

---

## Tech Stack

| Layer | Tools |
|-------|-------|
| Analysis | Python, pandas, matplotlib, seaborn, Jupyter |
| Storage | SQL Server 2019+ |
| Visualization | Power BI Desktop |
| Query | T-SQL |
