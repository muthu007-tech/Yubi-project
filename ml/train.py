"""Train and persist the Scikit-learn safety classification pipeline."""

import json
import os
from datetime import datetime, timezone
import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    precision_recall_fscore_support,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline

from ml.dataset_generator import LABELS, generate_synthetic_dataset, save_dataset_csv


def build_pipeline() -> Pipeline:
    features = FeatureUnion(
        [
            (
                "word_tfidf",
                TfidfVectorizer(
                    ngram_range=(1, 2),
                    max_features=8000,
                    sublinear_tf=True,
                    lowercase=True,
                ),
            ),
            (
                "char_tfidf",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    max_features=8000,
                    sublinear_tf=True,
                    lowercase=True,
                ),
            ),
        ]
    )
    clf = LogisticRegression(
        C=2.0,
        max_iter=1000,
        class_weight="balanced",
        random_state=42,
    )
    return Pipeline([("features", features), ("classifier", clf)])


def train_and_save(
    model_path: str = "ml/artifacts/safety_model.joblib",
    metrics_path: str = "ml/artifacts/model_metrics.json",
    dataset_path: str = "ml/artifacts/synthetic_dataset.csv",
    n_per_class: int = 250,
    seed: int = 42,
) -> dict:
    samples = generate_synthetic_dataset(n_per_class=n_per_class, seed=seed)
    save_dataset_csv(samples, dataset_path)

    texts = [s.transcript for s in samples]
    labels = [s.label for s in samples]

    X_train, X_test, y_train, y_test = train_test_split(
        texts, labels, test_size=0.2, random_state=seed, stratify=labels
    )

    pipeline = build_pipeline()
    pipeline.fit(X_train, y_train)

    y_pred = pipeline.predict(X_test)
    accuracy = float(accuracy_score(y_test, y_pred))
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_test, y_pred, average="weighted", zero_division=0
    )
    macro_p, macro_r, macro_f1, _ = precision_recall_fscore_support(
        y_test, y_pred, average="macro", zero_division=0
    )
    cm = confusion_matrix(y_test, y_pred, labels=LABELS).tolist()
    report = classification_report(y_test, y_pred, labels=LABELS, output_dict=True, zero_division=0)

    os.makedirs(os.path.dirname(model_path), exist_ok=True)
    joblib.dump(
        {
            "pipeline": pipeline,
            "labels": LABELS,
            "model_version": "tfidf-logreg-v1.0.0",
            "trained_at": datetime.now(timezone.utc).isoformat(),
        },
        model_path,
    )

    metrics = {
        "model_version": "tfidf-logreg-v1.0.0",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "dataset_total": len(samples),
        "train_size": len(X_train),
        "test_size": len(X_test),
        "labels": LABELS,
        "accuracy": round(accuracy, 4),
        "weighted_precision": round(float(precision), 4),
        "weighted_recall": round(float(recall), 4),
        "weighted_f1": round(float(f1), 4),
        "macro_precision": round(float(macro_p), 4),
        "macro_recall": round(float(macro_r), 4),
        "macro_f1": round(float(macro_f1), 4),
        "confusion_matrix": cm,
        "per_class_report": report,
    }

    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2)

    return metrics


if __name__ == "__main__":
    result = train_and_save()
    print(json.dumps({k: v for k, v in result.items() if k != "per_class_report"}, indent=2))
