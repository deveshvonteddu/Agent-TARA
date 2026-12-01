"""Independently score saved artifacts and render the chronological evaluation."""
import argparse
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

from train_models import DATASETS, MODELS, ROOT, DataValidator, ModelEvaluator, ModelRegistry, dataset_partitions, split_metadata


def evaluate_artifacts(registry, manifest, domain, part):
    prefix = f"{domain}_"
    prep = registry.load_artifact(prefix + "preprocessor", manifest)
    x = prep.transform(part)
    iso = registry.load_artifact(prefix + "isolation_forest", manifest)
    flags = iso.predict(x)
    # Preserve the historical baseline's clipped-score ROC-AUC convention.
    scores = iso.raw_score(x) if getattr(iso, "validation_threshold", None) is not None else iso.score(x)
    result = {"isolation_forest": ModelEvaluator.evaluate_binary(part.is_anomaly, flags, scores)}
    xgb_flags = None
    for algorithm in MODELS[1:]:
        model = registry.load_artifact(prefix + algorithm, manifest)
        prediction = model.predict(x)
        result[algorithm] = ModelEvaluator.evaluate_multiclass(part.attack_type, prediction, model.classes_)
        if algorithm == "xgboost":
            xgb_flags = prediction != "Normal"
    result["detector_or_classifier"] = ModelEvaluator.evaluate_binary(
        part.is_anomaly, np.logical_or(flags, xgb_flags)
    )
    return result


def metric_row(name, result):
    cm = result["confusion_matrix"]
    return (
        f"| {name} | {result['precision']:.4f} | {result['recall']:.4f} | {result['f1_score']:.4f} | "
        f"{result['false_positive_rate']:.4f} | {result['roc_auc'] if result['roc_auc'] is not None else '—'} | "
        f"{cm['true_negative']}, {cm['false_positive']}, {cm['false_negative']}, {cm['true_positive']} |"
    )


def generate_report(root, baseline_dir=None):
    registry = ModelRegistry(str(root / "models"))
    manifest = registry.load_all_metadata()
    baseline = ModelRegistry(str(baseline_dir)) if baseline_dir else None
    baseline_manifest = baseline.load_all_metadata() if baseline else None
    lines = [
        "# TARA chronological ML evaluation",
        "",
        f"Active artifact run `{manifest['water_preprocessor']['run_id']}`. Values below were recalculated by loading the saved artifacts and predicting on the named partitions.",
        "",
        "Both corpora are synthetic. Each incident class is represented by one contiguous episode. "
        "Electricity Harmonic Resonance crosses the train/validation boundary, so its validation rows are "
        "continuations of a training episode. Water validation contains only Chemical Overdose incident rows. "
        "The holdout remains the original final 1,753 rows in each domain. These results characterize these two "
        "synthetic holdout episodes only, and supervised performance on future instances of trained incident classes remains unverified.",
        "",
        "The training validator rejects missing and non-finite feature values, out-of-order or duplicate timestamps, "
        "inconsistent labels and values outside declared bounds. No fill, clipping or feature selection is performed. "
        "RobustScaler and explanation moments are fitted on training data only. Neither labels nor timestamp-derived columns are input features.",
        "",
        "Isolation Forest uses 150 trees fitted on the full training partition, including labeled incidents. "
        "The former sklearn contamination-based cutoff was derived from training. The active cutoff maximizes anomaly F1 on validation only, "
        "breaking ties toward a higher cutoff. The active ROC-AUC uses raw scores. The display score is clipped after training-percentile scaling.",
        "",
        "Random Forest uses 120 trees, depth 10 and balanced class weights. XGBoost uses 150 estimators, depth 6, learning rate 0.08, "
        "and a sorted training-only class encoder. Classifier settings were retained because validation offers no independent "
        "episodes for meaningful supervised model selection. Neither classifier was selected by looking at test performance.",
        "",
        "The API's former ensemble selector is an alias for detector plus classifier. Send either all named registry features or an exact-length vector in registry order. Unavailable artifacts return HTTP 503. Isolation Forest decides the alert and "
        "XGBoost provides independent class output. The OR comparator is shown for both partitions to quantify how many alerts it would add.",
        "",
        "Smallest dataset correction for a future experiment: collect or generate independent episodes of each existing class with separate "
        "seeds and varied operating conditions. Split by time and whole episode before fitting, ensuring repeated classes have independent "
        "train, validation and test episodes. Keep this year's original holdout as an unseen-incident benchmark. Replay identification "
        "also needs temporal inputs or a separate temporal check because the saved classifiers consume single rows.",
    ]
    for domain, filename in DATASETS.items():
        path, parts = dataset_partitions(root, domain)
        frame = pd.concat(parts)
        raw = pd.read_csv(root / "data" / "raw" / filename.replace("_clean", ""))
        processed = pd.read_csv(path)
        DataValidator.validate_dataset(raw, domain)
        meta = manifest[f"{domain}_preprocessor"]
        if meta["dataset_sha256"] != hashlib.sha256(path.read_bytes()).hexdigest():
            raise ValueError(f"Dataset differs from the published run: {domain}")
        prep = registry.load_artifact(f"{domain}_preprocessor", manifest)
        if prep.feature_names != meta["features"]:
            raise ValueError(f"Feature order differs from the manifest: {domain}")
        features = meta["features"]
        bounds = split_metadata(parts)
        if bounds != meta["splits"]:
            raise ValueError(f"Split boundaries differ from the manifest: {domain}")
        lines += [
            "", f"## {domain.capitalize()}", "",
            f"Records {len(frame)}. Normal {int((frame.is_anomaly == 0).sum())}. Anomalous {int(frame.is_anomaly.sum())}.",
            f"Raw and processed missing cells {int(raw.isna().sum().sum())} and {int(processed.isna().sum().sum())}. "
            f"Duplicate full rows {int(raw.duplicated().sum())} and {int(processed.duplicated().sum())}. "
            f"Duplicate feature vectors {int(raw[features].duplicated().sum())} and {int(processed[features].duplicated().sum())}. "
            "No non-finite or invalid values under the declared numeric bounds and label checks.",
            "",
            "Model features and inferred CSV types", "",
            ", ".join(f"`{f}` ({processed.dtypes[f]})" for f in features) + ".",
            "Other columns are timestamp and attack_type as text, plus is_anomaly, hour and day_of_week as integers.",
            "",
            "| Partition | Zero-based rows (inclusive) | First UTC observation | Last UTC observation |",
            "|---|---|---|---|",
        ]
        for name, bound in bounds.items():
            lines.append(f"| {name} | {bound['start_row']}–{bound['end_row']} | {bound['start']} | {bound['end']} |")
        lines += ["", "| Label | Train | Validation | Test | Total | Incident rows (inclusive) |",
                  "|---|---:|---:|---:|---:|---|"]
        for label, rows in frame.groupby("attack_type"):
            counts = [bound["class_counts"].get(label, 0) for bound in bounds.values()]
            incident_rows = f"{rows.index[0]}–{rows.index[-1]}" if label != "Normal" else "Throughout"
            lines.append(f"| {label} | {counts[0]} | {counts[1]} | {counts[2]} | {len(rows)} | {incident_rows} |")
        iso_meta = manifest[f"{domain}_isolation_forest"]
        lines += ["", f"Isolation Forest contamination setting {iso_meta['contamination']}. Active raw cutoff {iso_meta['validation_threshold']:.12f}.",
                  "", "| Partition and decision | Precision | Recall | F1 | False-positive rate | ROC-AUC | TN, FP, FN, TP |",
                  "|---|---:|---:|---:|---:|---:|---|"]
        for name, part in zip(("validation", "test"), parts[1:]):
            current = evaluate_artifacts(registry, manifest, domain, part)
            if baseline:
                old = evaluate_artifacts(baseline, baseline_manifest, domain, part)
                lines.append(metric_row(f"{name}, previous detector", old["isolation_forest"]))
                lines.append(metric_row(f"{name}, previous OR", old["detector_or_classifier"]))
            lines.append(metric_row(f"{name}, calibrated detector", current["isolation_forest"]))
            lines.append(metric_row(f"{name}, calibrated detector OR classifier", current["detector_or_classifier"]))
            for alg in MODELS:
                metric_key = "metrics" if name == "test" else "validation_metrics"
                if current[alg] != manifest[f"{domain}_{alg}"][metric_key]:
                    raise ValueError(f"Predictions differ from {domain} {alg} {name} manifest metrics")
            if name == "test":
                test_results = current
                before_test = old if baseline else None

        for algorithm in MODELS[1:]:
            result = test_results[algorithm]
            lines += [
                "", f"### {algorithm.replace('_', ' ').title()} test results", "",
                f"Accuracy {result['accuracy']:.4f}. Predicted counts {result['prediction_counts']}.",
                f"Unseen test classes {', '.join(result['unseen_test_classes'])}.",
                f"Training classes without test support {', '.join(result['training_classes_without_test_support'])}.",
                "", "| Label or average | Precision | Recall | F1 | Support |",
                "|---|---:|---:|---:|---:|",
            ]
            summaries = {**result["per_class_summary"], "Macro": result["macro_average"], "Weighted": result["weighted_average"]}
            for label, stats in summaries.items():
                lines.append(f"| {label} | {stats['precision']:.4f} | {stats['recall']:.4f} | {stats['f1_score']:.4f} | {stats['support']} |")
            labels = result["confusion_labels"]
            lines += ["", "Confusion matrix rows are true labels and columns are predictions.", "",
                      "| True / predicted | " + " | ".join(labels) + " |",
                      "|---|" + "---:|" * len(labels)]
            for label, values in zip(labels, result["confusion_matrix"]):
                lines.append(f"| {label} | " + " | ".join(map(str, values)) + " |")
            if before_test:
                lines.extend(("", f"Before and after per-class metrics, prediction counts and confusion matrices are {'identical' if result == before_test[algorithm] else 'different'}."))
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-models", type=Path)
    args = parser.parse_args()
    output = ROOT / "docs" / "MODEL_PERFORMANCE_REPORT.md"
    output.write_text(generate_report(ROOT, args.baseline_models), encoding="utf-8")
    print(output)
