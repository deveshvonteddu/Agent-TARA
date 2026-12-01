"""
TARA ML Evaluation & Validation Metrics Module
Computes authentic, non-fabricated performance metrics on held-out test splits.
"""

from typing import Dict, Any, List, Optional
import numpy as np
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score,
    roc_auc_score, confusion_matrix, classification_report
)

class ModelEvaluator:
    @staticmethod
    def evaluate_binary(
        y_true: np.ndarray,
        y_pred: np.ndarray,
        y_proba: Optional[np.ndarray] = None
    ) -> Dict[str, Any]:
        """
        Evaluate binary anomaly or threat detection model on true held-out test labels.
        """
        acc = float(accuracy_score(y_true, y_pred))
        prec = float(precision_score(y_true, y_pred, zero_division=0))
        rec = float(recall_score(y_true, y_pred, zero_division=0))
        f1 = float(f1_score(y_true, y_pred, zero_division=0))

        cm = confusion_matrix(y_true, y_pred, labels=[0, 1]).tolist()
        tn = cm[0][0] if len(cm) > 1 else 0
        fp = cm[0][1] if len(cm) > 1 else 0
        fn = cm[1][0] if len(cm) > 1 else 0
        tp = cm[1][1] if len(cm) > 1 else 0

        fpr = float(fp / (fp + tn)) if (fp + tn) > 0 else 0.0

        roc_auc = None
        if y_proba is not None and len(np.unique(y_true)) > 1:
            try:
                # If 2D proba array passed, take positive class column
                prob_vec = y_proba[:, 1] if y_proba.ndim == 2 else y_proba
                roc_auc = float(roc_auc_score(y_true, prob_vec))
            except Exception:
                roc_auc = None

        return {
            "accuracy": round(acc, 4),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1_score": round(f1, 4),
            "false_positive_rate": round(fpr, 4),
            "roc_auc": round(roc_auc, 4) if roc_auc is not None else None,
            "confusion_matrix": {
                "true_negative": tn,
                "false_positive": fp,
                "false_negative": fn,
                "true_positive": tp
            },
            "sample_counts": {
                "total_test_samples": len(y_true),
                "actual_attacks": int(np.sum(y_true)),
                "actual_normals": int(len(y_true) - np.sum(y_true))
            }
        }

    @staticmethod
    def evaluate_multiclass(
        y_true: np.ndarray,
        y_pred: np.ndarray,
        classes: List[str]
    ) -> Dict[str, Any]:
        """Evaluate multi-class cyber incident attribution model."""
        acc = float(accuracy_score(y_true, y_pred))
        macro_f1 = float(f1_score(y_true, y_pred, average="macro", zero_division=0))
        weighted_f1 = float(f1_score(y_true, y_pred, average="weighted", zero_division=0))

        # Include every observed truth/prediction label in the scored matrix.
        # Training-only classes are listed separately and receive no test claim.
        labels = sorted(set(y_true) | set(y_pred))
        report = classification_report(y_true, y_pred, labels=labels, output_dict=True, zero_division=0)

        def summarize(metrics):
            return {
                "precision": round(float(metrics["precision"]), 4),
                "recall": round(float(metrics["recall"]), 4),
                "f1_score": round(float(metrics["f1-score"]), 4),
                "support": int(metrics["support"]),
            }

        return {
            "accuracy": round(acc, 4),
            "macro_f1": round(macro_f1, 4),
            "weighted_f1": round(weighted_f1, 4),
            "macro_average": summarize(report["macro avg"]),
            "weighted_average": summarize(report["weighted avg"]),
            "per_class_summary": {label: summarize(report[label]) for label in labels},
            "confusion_labels": labels,
            "confusion_matrix": confusion_matrix(y_true, y_pred, labels=labels).tolist(),
            "prediction_counts": {label: int(np.sum(y_pred == label)) for label in labels},
            "unseen_test_classes": sorted(set(y_true) - set(classes)),
            "training_classes_without_test_support": sorted(set(classes) - set(y_true)),
        }
