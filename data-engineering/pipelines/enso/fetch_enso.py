"""
FireFusion Data Engineering Pipeline — El Niño (ENSO) Data Ingestion & Processing
Dataset: NOAA Climate Prediction Center (CPC) Oceanic Niño Index (ONI)
"""

import argparse
import os
import subprocess
import sys
import logging
from datetime import datetime
import pandas as pd
import urllib.request

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

# Base directories following repository architecture
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RAW_DATA_DIR = os.path.join(BASE_DIR, "data", "raw")
PROCESSED_DATA_DIR = os.path.join(BASE_DIR, "data", "processed")
DICTIONARY_DIR = os.path.join(BASE_DIR, "data", "data_dictionaries")
DOCS_DIR = os.path.join(BASE_DIR, "data", "docs")
DATASETS_ENSO_DIR = os.path.join(BASE_DIR, "datasets", "enso")

# Official NOAA CPC ONI ASCII Endpoint
NOAA_ONI_URL = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"


def _date_stamp():
    return datetime.now().strftime("%Y%m%d")


def create_directories():
    """Ensure all team architectural directories exist."""
    for folder in [RAW_DATA_DIR, PROCESSED_DATA_DIR, DICTIONARY_DIR, DOCS_DIR, DATASETS_ENSO_DIR]:
        os.makedirs(folder, exist_ok=True)
        logger.info(f"Directory verified: {folder}")


def fetch_raw_data(date_stamp=None):
    """
    Stage 2: Extraction — Fetch untouched raw dataset from NOAA CPC and preserve in data/raw/.
    """
    raw_filename = f"noaa_cpc_enso_oni_raw_{date_stamp or _date_stamp()}.ascii"
    raw_filepath = os.path.join(RAW_DATA_DIR, raw_filename)
    
    logger.info(f"Fetching raw ENSO data from: {NOAA_ONI_URL}")
    urllib.request.urlretrieve(NOAA_ONI_URL, raw_filepath)
    logger.info(f"Raw data successfully preserved in: {raw_filepath}")
    return raw_filepath


def transform_and_standardise(raw_filepath):
    """Save both CSVs and return the standardised DataFrame."""
    df_clean, _ = _transform_and_save(raw_filepath, _date_stamp())
    return df_clean


def _transform_and_save(raw_filepath, date_stamp):
    """
    Stage 4: Transformation — Clean and align with FireFusion Star Schema & Time_Registry.
    Saves to data/processed/ and datasets/enso/.
    """
    logger.info(f"Transforming raw data: {raw_filepath}")
    
    # Read space-delimited ASCII file from NOAA raw storage
    df_raw = pd.read_csv(raw_filepath, sep=r'\s+')
    logger.info(f"Raw record count: {len(df_raw)} rows")
    
    # Map season acronym (SEAS) to 2-digit month integer
    seas_to_month = {
        'DJF': 1, 'JFM': 2, 'FMA': 3, 'MAM': 4,
        'AMJ': 5, 'MJJ': 6, 'JJA': 7, 'JAS': 8,
        'ASO': 9, 'SON': 10, 'OND': 11, 'NDJ': 12
    }
    
    df = df_raw.copy()
    df['month'] = df['SEAS'].map(seas_to_month)
    
    # Clean Year-Month column string (e.g. '2019-12')
    df['record_year_month'] = df['YR'].astype(str) + '-' + df['month'].astype(str).str.zfill(2)
    
    # Construct standard month-start datetime ('YYYY-MM-01 00:00:00')
    df['datetime_record'] = pd.to_datetime(df['record_year_month'] + '-01 00:00:00')
    
    # Calculate integer time_id following team Time_Registry standard (YYYYMMDDHH)
    df['time_id'] = df['datetime_record'].dt.strftime('%Y%m0100').astype(int)
    
    # Clean ONI Anomaly value
    df['oni_anomaly'] = pd.to_numeric(df['ANOM'], errors='coerce')

    # The lag lookup needs one observation per month. Never choose between conflicting readings.
    observation = ['record_year_month', 'oni_anomaly']
    if 'TOTAL' in df:
        observation.append('TOTAL')
    df = df.drop_duplicates(subset=observation).copy()
    conflicts = df.loc[df['record_year_month'].duplicated(), 'record_year_month']
    if not conflicts.empty:
        raise ValueError(f"Conflicting ENSO observations for {', '.join(sorted(conflicts.unique()))}")
    
    # Derive ENSO Phase categorisation
    def assign_phase(anom):
        if anom >= 0.5:
            return 'El Nino'
        elif anom <= -0.5:
            return 'La Nina'
        else:
            return 'Neutral'
            
    df['enso_phase'] = df['oni_anomaly'].map(assign_phase, na_action='ignore')
    
    # Derive 6-month pre-conditioning lag feature (oni_lag6m)
    anomaly_by_month = df.set_index('datetime_record')['oni_anomaly']
    lag_month = df['datetime_record'] - pd.DateOffset(months=6)
    df['oni_lag6m'] = lag_month.map(anomaly_by_month)
    
    # Data Lineage origin tag 
    df['original_source'] = 'NOAA_CPC_ONI'
    
    # Sort chronologically
    df_sorted = df.sort_values('datetime_record').reset_index(drop=True)
    
    # Generate explicit entity Primary Key enso_id
    df_sorted['enso_id'] = range(1, len(df_sorted) + 1)
    
    # Select final schema-aligned columns with enso_id first
    final_cols = ['enso_id', 'time_id', 'datetime_record', 'record_year_month', 'oni_anomaly', 'enso_phase', 'oni_lag6m', 'original_source']
    df_clean = df_sorted[final_cols]
    
    # 1. Save processed CSV file to data/processed/ 
    processed_filename = f"noaa_cpc_enso_oni_processed_{date_stamp}.csv"
    processed_filepath = os.path.join(PROCESSED_DATA_DIR, processed_filename)
    df_clean.to_csv(processed_filepath, index=False)
    logger.info(f"Processed dataset saved to: {processed_filepath}")
    
    # 2. Save dataset copy to datasets/enso/
    enso_dataset_filename = f"noaa_cpc_enso_oni_{date_stamp}.csv"
    enso_dataset_path = os.path.join(DATASETS_ENSO_DIR, enso_dataset_filename)
    df_clean.to_csv(enso_dataset_path, index=False)
    logger.info(f"Standard dataset copy saved to: {enso_dataset_path}")
    
    return df_clean, processed_filepath


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--enrich", action="store_true",
                        help="Run fire climate enrichment with this run's processed ENSO CSV.")
    args = parser.parse_args(argv)

    logger.info("Starting El Niño (ENSO) Data Engineering Pipeline...")
    create_directories()
    date_stamp = _date_stamp()
    raw_path = fetch_raw_data(date_stamp)
    _, processed_path = _transform_and_save(raw_path, date_stamp)
    if args.enrich:
        script = os.path.join(BASE_DIR, "pipelines", "fire_climate_enrichment", "enrich_fire_climate.py")
        subprocess.run(
            [sys.executable, script, "--enso-file", processed_path],
            check=True, cwd=os.path.dirname(BASE_DIR),
        )
    logger.info("EL NIÑO DATA PIPELINE COMPLETED SUCCESSFULLY!")


if __name__ == "__main__":
    main()
