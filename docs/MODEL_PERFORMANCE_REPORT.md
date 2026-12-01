# TARA chronological ML evaluation

Active artifact run `020d231e42aa`. Values below were recalculated by loading the saved artifacts and predicting on the named partitions.

Both corpora are synthetic. Each incident class is represented by one contiguous episode. Electricity Harmonic Resonance crosses the train/validation boundary, so its validation rows are continuations of a training episode. Water validation contains only Chemical Overdose incident rows. The holdout remains the original final 1,753 rows in each domain. These results characterize these two synthetic holdout episodes only, and supervised performance on future instances of trained incident classes remains unverified.

The training validator rejects missing and non-finite feature values, out-of-order or duplicate timestamps, inconsistent labels and values outside declared bounds. No fill, clipping or feature selection is performed. RobustScaler and explanation moments are fitted on training data only. Neither labels nor timestamp-derived columns are input features.

Isolation Forest uses 150 trees fitted on the full training partition, including labeled incidents. The former sklearn contamination-based cutoff was derived from training. The active cutoff maximizes anomaly F1 on validation only, breaking ties toward a higher cutoff. The active ROC-AUC uses raw scores. The display score is clipped after training-percentile scaling.

Random Forest uses 120 trees, depth 10 and balanced class weights. XGBoost uses 150 estimators, depth 6, learning rate 0.08, and a sorted training-only class encoder. Classifier settings were retained because validation offers no independent episodes for meaningful supervised model selection. Neither classifier was selected by looking at test performance.

The API's former ensemble selector is an alias for detector plus classifier. Send either all named registry features or an exact-length vector in registry order. Unavailable artifacts return HTTP 503. Isolation Forest decides the alert and XGBoost provides independent class output. The OR comparator is shown for both partitions to quantify how many alerts it would add.

Smallest dataset correction for a future experiment: collect or generate independent episodes of each existing class with separate seeds and varied operating conditions. Split by time and whole episode before fitting, ensuring repeated classes have independent train, validation and test episodes. Keep this year's original holdout as an unseen-incident benchmark. Replay identification also needs temporal inputs or a separate temporal check because the saved classifiers consume single rows.

## Water

Records 8760. Normal 8390. Anomalous 370.
Raw and processed missing cells 0 and 0. Duplicate full rows 0 and 0. Duplicate feature vectors 0 and 0. No non-finite or invalid values under the declared numeric bounds and label checks.

Model features and inferred CSV types

`L_T1` (float64), `L_T2` (float64), `L_T3` (float64), `L_T4` (float64), `L_T5` (float64), `L_T6` (float64), `L_T7` (float64), `F_PU1` (float64), `F_PU2` (float64), `F_PU3` (float64), `F_PU4` (float64), `F_PU5` (float64), `F_PU6` (float64), `F_PU7` (float64), `F_PU8` (float64), `F_PU9` (float64), `F_PU10` (float64), `F_PU11` (float64), `F_V2` (float64), `P_J280` (float64), `P_J269` (float64), `P_J300` (float64), `P_J307` (float64), `P_J317` (float64), `turbidity_ntu` (float64), `free_chlorine_mg_l` (float64).
Other columns are timestamp and attack_type as text, plus is_anomaly, hour and day_of_week as integers.

| Partition | Zero-based rows (inclusive) | First UTC observation | Last UTC observation |
|---|---|---|---|
| train | 0–6131 | 2025-01-01T00:00:00+00:00 | 2025-09-13T11:00:00+00:00 |
| validation | 6132–7006 | 2025-09-13T12:00:00+00:00 | 2025-10-19T22:00:00+00:00 |
| test | 7007–8759 | 2025-10-19T23:00:00+00:00 | 2025-12-31T23:00:00+00:00 |

| Label | Train | Validation | Test | Total | Incident rows (inclusive) |
|---|---:|---:|---:|---:|---|
| Chemical_Overdose | 0 | 70 | 0 | 70 | 6400–6469 |
| Normal | 5912 | 805 | 1673 | 8390 | Throughout |
| Pump_Speed_Tampering | 60 | 0 | 0 | 60 | 3900–3959 |
| Replay_Attack | 0 | 0 | 80 | 80 | 7600–7679 |
| Sensor_Bias_Drift | 48 | 0 | 0 | 48 | 2500–2547 |
| Tank_Overflow_Surge | 72 | 0 | 0 | 72 | 1200–1271 |
| Valve_Freeze | 40 | 0 | 0 | 40 | 5100–5139 |

Isolation Forest contamination setting 0.045. Active raw cutoff 0.522030575593.

| Partition and decision | Precision | Recall | F1 | False-positive rate | ROC-AUC | TN, FP, FN, TP |
|---|---:|---:|---:|---:|---:|---|
| validation, previous detector | 0.8046 | 1.0000 | 0.8917 | 0.0211 | 0.9965 | 788, 17, 0, 70 |
| validation, previous OR | 0.8046 | 1.0000 | 0.8917 | 0.0211 | — | 788, 17, 0, 70 |
| validation, calibrated detector | 0.8974 | 1.0000 | 0.9459 | 0.0099 | 0.9965 | 797, 8, 0, 70 |
| validation, calibrated detector OR classifier | 0.8974 | 1.0000 | 0.9459 | 0.0099 | — | 797, 8, 0, 70 |
| test, previous detector | 0.1250 | 0.0625 | 0.0833 | 0.0209 | 0.7147 | 1638, 35, 75, 5 |
| test, previous OR | 0.1190 | 0.0625 | 0.0820 | 0.0221 | — | 1636, 37, 75, 5 |
| test, calibrated detector | 0.2222 | 0.0500 | 0.0816 | 0.0084 | 0.7147 | 1659, 14, 76, 4 |
| test, calibrated detector OR classifier | 0.2000 | 0.0500 | 0.0800 | 0.0096 | — | 1657, 16, 76, 4 |

### Random Forest test results

Accuracy 0.9544. Predicted counts {'Normal': 1753, 'Replay_Attack': 0}.
Unseen test classes Replay_Attack.
Training classes without test support Pump_Speed_Tampering, Sensor_Bias_Drift, Tank_Overflow_Surge, Valve_Freeze.

| Label or average | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| Normal | 0.9544 | 1.0000 | 0.9766 | 1673 |
| Replay_Attack | 0.0000 | 0.0000 | 0.0000 | 80 |
| Macro | 0.4772 | 0.5000 | 0.4883 | 1753 |
| Weighted | 0.9108 | 0.9544 | 0.9321 | 1753 |

Confusion matrix rows are true labels and columns are predictions.

| True / predicted | Normal | Replay_Attack |
|---|---:|---:|
| Normal | 1673 | 0 |
| Replay_Attack | 80 | 0 |

Before and after per-class metrics, prediction counts and confusion matrices are identical.

### Xgboost test results

Accuracy 0.9532. Predicted counts {'Normal': 1751, np.str_('Pump_Speed_Tampering'): 2, 'Replay_Attack': 0}.
Unseen test classes Replay_Attack.
Training classes without test support Pump_Speed_Tampering, Sensor_Bias_Drift, Tank_Overflow_Surge, Valve_Freeze.

| Label or average | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| Normal | 0.9543 | 0.9988 | 0.9761 | 1673 |
| Pump_Speed_Tampering | 0.0000 | 0.0000 | 0.0000 | 0 |
| Replay_Attack | 0.0000 | 0.0000 | 0.0000 | 80 |
| Macro | 0.3181 | 0.3329 | 0.3254 | 1753 |
| Weighted | 0.9108 | 0.9532 | 0.9315 | 1753 |

Confusion matrix rows are true labels and columns are predictions.

| True / predicted | Normal | Pump_Speed_Tampering | Replay_Attack |
|---|---:|---:|---:|
| Normal | 1671 | 2 | 0 |
| Pump_Speed_Tampering | 0 | 0 | 0 |
| Replay_Attack | 80 | 0 | 0 |

Before and after per-class metrics, prediction counts and confusion matrices are identical.

## Electricity

Records 8760. Normal 8470. Anomalous 290.
Raw and processed missing cells 0 and 0. Duplicate full rows 0 and 0. Duplicate feature vectors 0 and 0. No non-finite or invalid values under the declared numeric bounds and label checks.

Model features and inferred CSV types

`global_active_power_kw` (float64), `global_reactive_power_kvar` (float64), `voltage_v` (float64), `current_a` (float64), `power_factor` (float64), `frequency_hz` (float64), `thd_percent` (float64), `substation_temp_c` (float64).
Other columns are timestamp and attack_type as text, plus is_anomaly, hour and day_of_week as integers.

| Partition | Zero-based rows (inclusive) | First UTC observation | Last UTC observation |
|---|---|---|---|
| train | 0–6131 | 2025-01-01T00:00:00+00:00 | 2025-09-13T11:00:00+00:00 |
| validation | 6132–7006 | 2025-09-13T12:00:00+00:00 | 2025-10-19T22:00:00+00:00 |
| test | 7007–8759 | 2025-10-19T23:00:00+00:00 | 2025-12-31T23:00:00+00:00 |

| Label | Train | Validation | Test | Total | Incident rows (inclusive) |
|---|---:|---:|---:|---:|---|
| False_Data_Injection | 60 | 0 | 0 | 60 | 4800–4859 |
| Frequency_Instability | 40 | 0 | 0 | 40 | 3500–3539 |
| Harmonic_Resonance | 32 | 18 | 0 | 50 | 6100–6149 |
| Normal | 5910 | 857 | 1703 | 8470 | Throughout |
| Thermal_Overload | 0 | 0 | 50 | 50 | 7400–7449 |
| Voltage_Sag | 60 | 0 | 0 | 60 | 2100–2159 |
| Voltage_Surge | 30 | 0 | 0 | 30 | 800–829 |

Isolation Forest contamination setting 0.035. Active raw cutoff 0.605456596546.

| Partition and decision | Precision | Recall | F1 | False-positive rate | ROC-AUC | TN, FP, FN, TP |
|---|---:|---:|---:|---:|---:|---|
| validation, previous detector | 0.6000 | 1.0000 | 0.7500 | 0.0140 | 1.0 | 845, 12, 0, 18 |
| validation, previous OR | 0.5806 | 1.0000 | 0.7347 | 0.0152 | — | 844, 13, 0, 18 |
| validation, calibrated detector | 1.0000 | 1.0000 | 1.0000 | 0.0000 | 1.0 | 857, 0, 0, 18 |
| validation, calibrated detector OR classifier | 0.9474 | 1.0000 | 0.9730 | 0.0012 | — | 856, 1, 0, 18 |
| test, previous detector | 0.1562 | 0.1000 | 0.1220 | 0.0159 | 0.8926 | 1676, 27, 45, 5 |
| test, previous OR | 0.1515 | 0.1000 | 0.1205 | 0.0164 | — | 1675, 28, 45, 5 |
| test, calibrated detector | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.8926 | 1703, 0, 50, 0 |
| test, calibrated detector OR classifier | 0.0000 | 0.0000 | 0.0000 | 0.0012 | — | 1701, 2, 50, 0 |

### Random Forest test results

Accuracy 0.9709. Predicted counts {'Frequency_Instability': 1, 'Normal': 1752, 'Thermal_Overload': 0}.
Unseen test classes Thermal_Overload.
Training classes without test support False_Data_Injection, Frequency_Instability, Harmonic_Resonance, Voltage_Sag, Voltage_Surge.

| Label or average | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| Frequency_Instability | 0.0000 | 0.0000 | 0.0000 | 0 |
| Normal | 0.9715 | 0.9994 | 0.9852 | 1703 |
| Thermal_Overload | 0.0000 | 0.0000 | 0.0000 | 50 |
| Macro | 0.3238 | 0.3331 | 0.3284 | 1753 |
| Weighted | 0.9438 | 0.9709 | 0.9571 | 1753 |

Confusion matrix rows are true labels and columns are predictions.

| True / predicted | Frequency_Instability | Normal | Thermal_Overload |
|---|---:|---:|---:|
| Frequency_Instability | 0 | 0 | 0 |
| Normal | 1 | 1702 | 0 |
| Thermal_Overload | 0 | 50 | 0 |

Before and after per-class metrics, prediction counts and confusion matrices are identical.

### Xgboost test results

Accuracy 0.9703. Predicted counts {'Normal': 1751, 'Thermal_Overload': 0, np.str_('Voltage_Surge'): 2}.
Unseen test classes Thermal_Overload.
Training classes without test support False_Data_Injection, Frequency_Instability, Harmonic_Resonance, Voltage_Sag, Voltage_Surge.

| Label or average | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| Normal | 0.9714 | 0.9988 | 0.9849 | 1703 |
| Thermal_Overload | 0.0000 | 0.0000 | 0.0000 | 50 |
| Voltage_Surge | 0.0000 | 0.0000 | 0.0000 | 0 |
| Macro | 0.3238 | 0.3329 | 0.3283 | 1753 |
| Weighted | 0.9437 | 0.9703 | 0.9569 | 1753 |

Confusion matrix rows are true labels and columns are predictions.

| True / predicted | Normal | Thermal_Overload | Voltage_Surge |
|---|---:|---:|---:|
| Normal | 1701 | 0 | 2 |
| Thermal_Overload | 50 | 0 | 0 |
| Voltage_Surge | 0 | 0 | 0 |

Before and after per-class metrics, prediction counts and confusion matrices are identical.
