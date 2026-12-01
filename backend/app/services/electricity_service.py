import io
import json
import uuid
import datetime
import pandas as pd
import numpy as np
from typing import Dict, Any, List, Optional, Tuple
from app.ml.data_validation import DataValidator
from sqlalchemy.orm import Session
from app.models.models import ElectricityTelemetry, DatasetRecord

class ElectricityService:
    """
    TARA Electricity Telemetry & Dataset Processing Service.
    Supports CSV uploads, schema validation, missing-value profiling,
    statistical anomaly detection (Z-scores & IQR), and time-series extraction.
    """

    EXPECTED_COLUMNS = [
        "Global_active_power",
        "Global_reactive_power",
        "Voltage",
        "Global_intensity"
    ]

    @staticmethod
    def process_csv_upload(
        db: Session,
        file_bytes: bytes,
        filename: str,
        max_rows_to_ingest: int = 200,
        asset_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Validate and parse electricity telemetry CSV file."""
        try:
            # Try reading with comma, semicolon, or tab separators
            sample_text = file_bytes[:4096].decode("utf-8", errors="ignore")
            sep = ";" if ";" in sample_text and "," not in sample_text else ","
            
            df = pd.read_csv(io.BytesIO(file_bytes), sep=sep, nrows=5000, low_memory=False)
        except Exception as e:
            return {"success": False, "error": f"Failed to parse CSV file: {str(e)}"}

        total_rows = len(df)
        columns = list(df.columns)
        if not total_rows:
            return {"success": False, "error": "CSV contains no telemetry rows"}
        
        # Missing values profile
        missing_dict = {col: int(df[col].isna().sum()) for col in columns}

        # Check timestamp columns
        date_col = next((c for c in columns if c.lower() in ["date", "datetime", "timestamp", "time"]), None)
        
        # Check active power column
        power_col = next((c for c in columns if "active_power" in c.lower() or "power" in c.lower() or "kw" in c.lower() or "mw" in c.lower()), None)
        
        model_columns = {}
        timestamps = None
        if asset_id is not None:
            by_name = {name.strip().lower(): name for name in columns}
            aliases = {
                "global_active_power_kw": "global_active_power",
                "global_reactive_power_kvar": "global_reactive_power",
                "voltage_v": "voltage",
                "current_a": "global_intensity",
            }
            for feature in DataValidator.ELECTRICITY_FEATURES:
                column = by_name.get(feature) or by_name.get(aliases.get(feature, feature))
                if column is not None:
                    model_columns[feature] = pd.to_numeric(df[column], errors="coerce")
            power_col = by_name.get("global_active_power_kw") or by_name.get("global_active_power")
            if power_col is None or not np.isfinite(model_columns["global_active_power_kw"]).all():
                return {"success": False, "error": "Attributed CSVs require finite active power readings in kW"}
            if "timestamp" in by_name or "datetime" in by_name:
                column = by_name.get("timestamp") or by_name["datetime"]
                timestamps = pd.to_datetime(df[column], format="ISO8601", utc=True, errors="coerce")
            elif "date" in by_name and "time" in by_name:
                dates = df[by_name["date"]].astype(str) + " " + df[by_name["time"]].astype(str)
                timestamps = pd.to_datetime(dates, format="%d/%m/%Y %H:%M:%S", utc=True, errors="coerce")
            if timestamps is None or timestamps.isna().any():
                return {"success": False, "error": "Attributed CSVs require ISO timestamps or UCI Date and Time columns"}

        if not power_col:
            # Fallback to first numeric column
            numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
            if numeric_cols:
                power_col = numeric_cols[0]
            else:
                return {
                    "success": False,
                    "error": "No valid electric power measurement column detected in CSV."
                }

        # Convert power column to numeric
        df[power_col] = pd.to_numeric(df[power_col], errors="coerce").fillna(0.0)

        # Statistical Anomaly Detection (Z-score & Rolling IQR)
        mean_val = float(df[power_col].mean())
        std_val = float(df[power_col].std()) if float(df[power_col].std()) > 0 else 1.0
        z_scores = (df[power_col] - mean_val) / std_val

        # Ingest first max_rows_to_ingest into database for visualization and monitoring
        ingested_count = 0
        now = datetime.datetime.now(datetime.timezone.utc)
        
        preview_records = []
        for idx, row in df.head(max_rows_to_ingest).iterrows():
            z = float(z_scores.iloc[idx])
            val = float(row[power_col])
            is_anomaly = abs(z) > 2.8 # 2.8 sigma threshold

            if timestamps is None:
                # Unassigned legacy uploads retain their existing monitoring behavior.
                row_time = now - datetime.timedelta(minutes=max_rows_to_ingest - idx)
                active = round(val, 3)
                reactive = float(row.get("Global_reactive_power", 0.0) or 0.0) if "Global_reactive_power" in columns else None
                voltage = float(row.get("Voltage", 230.0) or 230.0)
                current = float(row.get("Global_intensity", 0.0) or 0.0) if "Global_intensity" in columns else None
                model_features = None
            else:
                measured = {
                    name: float(values.loc[idx])
                    for name, values in model_columns.items()
                    if np.isfinite(values.loc[idx])
                }
                row_time = timestamps.loc[idx].to_pydatetime()
                active = measured["global_active_power_kw"]
                reactive = measured.get("global_reactive_power_kvar")
                voltage = measured.get("voltage_v")
                current = measured.get("current_a")
                model_features = json.dumps(measured)

            telemetry = ElectricityTelemetry(
                asset_id=asset_id,
                timestamp=row_time,
                global_active_power=active,
                global_reactive_power=reactive,
                voltage=voltage,
                global_intensity=current,
                model_features=model_features,
                sub_metering_1=float(row.get("Sub_metering_1", 0.0) or 0.0),
                sub_metering_2=float(row.get("Sub_metering_2", 0.0) or 0.0),
                sub_metering_3=float(row.get("Sub_metering_3", 0.0) or 0.0),
                anomaly_flag=is_anomaly,
                anomaly_details=f"Z-score {z:.2f} exceeded 2.8 sigma threshold" if is_anomaly else None,
                is_simulated=False
            )
            db.add(telemetry)
            ingested_count += 1
            if len(preview_records) < 10:
                preview_records.append({
                    "index": int(idx),
                    "power": round(val, 3),
                    "z_score": round(z, 2),
                    "anomaly": is_anomaly
                })

        # Save Dataset Record
        dataset_rec = DatasetRecord(
            id=f"DS-ELEC-{uuid.uuid4().hex}",
            name=f"Electricity Dataset ({filename})",
            filename=filename,
            file_path="in-memory-ingestion",
            domain="Electricity",
            row_count=total_rows,
            column_names_json=str(columns),
            file_size_bytes=len(file_bytes),
            missing_values_json=str(missing_dict),
            status="Processed & Profiled"
        )
        db.add(dataset_rec)
        db.commit()

        return {
            "success": True,
            "filename": filename,
            "total_rows_parsed": total_rows,
            "rows_ingested": ingested_count,
            "detected_power_column": power_col,
            "mean_power": round(mean_val, 2),
            "std_deviation": round(std_val, 2),
            "anomalies_detected_in_sample": int((abs(z_scores) > 2.8).sum()),
            "columns": columns,
            "missing_values": missing_dict,
            "preview": preview_records
        }

    @staticmethod
    def get_consumption_summary(db: Session) -> Dict[str, Any]:
        """
        Calculate facility electrical energy consumption in kWh and compare against configured tariffs.
        Energy (kWh) = Power (kW) * duration (hours).
        Clearly distinguishes simulated demo telemetry from uploaded CSV meter data.
        """
        from app.core.config import settings

        records = db.query(ElectricityTelemetry).order_by(ElectricityTelemetry.timestamp.asc()).all()
        if not records:
            return {
                "has_data": False,
                "message": "No electricity meter telemetry recorded yet."
            }

        # Check if any records are uploaded vs simulated
        is_all_simulated = all(r.is_simulated for r in records)
        total_records = len(records)
        
        # Calculate kWh consumption
        total_kwh = 0.0
        peak_kwh = 0.0
        offpeak_kwh = 0.0
        powers = []
        voltages = []

        # Standard assumption: telemetry frames arrive at 1-minute intervals (1/60 hr) unless delta indicated
        for i, r in enumerate(records):
            kw = float(r.global_active_power or 0.0)
            powers.append(kw)
            if r.voltage:
                voltages.append(float(r.voltage))

            # Determine interval duration in hours
            interval_hours = 1.0 / 60.0 # Default 1 min
            if i > 0 and records[i-1].timestamp and r.timestamp:
                delta_sec = abs((r.timestamp - records[i-1].timestamp).total_seconds())
                if 1 <= delta_sec <= 3600:
                    interval_hours = delta_sec / 3600.0

            kwh_slice = kw * interval_hours
            total_kwh += kwh_slice

            # Peak hours: 12:00 - 18:00 (12 PM to 6 PM)
            hour = r.timestamp.hour if r.timestamp else 14
            if 12 <= hour < 18:
                peak_kwh += kwh_slice
            else:
                offpeak_kwh += kwh_slice

        std_tariff = settings.ELECTRICITY_TARIFF_STANDARD
        peak_tariff = settings.ELECTRICITY_TARIFF_PEAK
        offpeak_tariff = settings.ELECTRICITY_TARIFF_OFFPEAK

        cost_standard = round(total_kwh * std_tariff, 2)
        cost_time_of_use = round((peak_kwh * peak_tariff) + (offpeak_kwh * offpeak_tariff), 2)

        return {
            "has_data": True,
            "data_source_mode": "Simulated Demonstration Feed" if is_all_simulated else "Uploaded Meter CSV Feed",
            "is_simulated": is_all_simulated,
            "record_count": total_records,
            "total_consumption_kwh": round(total_kwh, 2),
            "peak_consumption_kwh": round(peak_kwh, 2),
            "offpeak_consumption_kwh": round(offpeak_kwh, 2),
            "peak_percentage": round((peak_kwh / total_kwh * 100), 1) if total_kwh > 0 else 0.0,
            "peak_power_kw": round(max(powers), 2) if powers else 0.0,
            "average_power_kw": round(sum(powers) / len(powers), 2) if powers else 0.0,
            "average_voltage_v": round(sum(voltages) / len(voltages), 1) if voltages else 230.0,
            "tariffs": {
                "standard_rate_per_kwh": std_tariff,
                "peak_rate_per_kwh": peak_tariff,
                "offpeak_rate_per_kwh": offpeak_tariff
            },
            "financial_estimates": {
                "flat_tariff_cost": cost_standard,
                "time_of_use_cost": cost_time_of_use,
                "currency": "USD"
            }
        }
