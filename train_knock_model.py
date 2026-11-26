#!/usr/bin/env python3

from pathlib import Path

import joblib
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
)
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from knock_audio import extract_features, read_wav

DATA_DIRECTORY = Path.home() / "knock-data"
MODEL_PATH = Path.home() / "knock_model.joblib"


def main():
    features = []
    labels = []

    # Numeric labels: 0 = other, 1 = secret.
    for label_name, label_number in [("other", 0), ("secret", 1)]:
        files = sorted((DATA_DIRECTORY / label_name).glob("*.wav"))

        print(f"{label_name}: {len(files)} recordings")

        if len(files) < 10:
            raise SystemExit(
                f"At least 10 {label_name} recordings are needed."
            )

        for path in files:
            audio = read_wav(path)
            features.append(extract_features(audio))
            labels.append(label_number)

    X = np.asarray(features)
    y = np.asarray(labels)

    print(f"Dataset shape: {X.shape}")

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.25,
        random_state=42,
        stratify=y,
    )

    model = Pipeline([
        ("scale", StandardScaler()),
        ("network", MLPClassifier(
            hidden_layer_sizes=(24,),
            solver="adam",
            alpha=0.01,
            batch_size=16,
            learning_rate_init=0.001,
            max_iter=300,
            early_stopping=True,
            validation_fraction=0.15,
            n_iter_no_change=25,
            random_state=42,
        )),
    ])

    print("Training...")
    model.fit(X_train, y_train)

    predictions = model.predict(X_test)

    print()
    print(f"Test accuracy: {accuracy_score(y_test, predictions):.3f}")
    print()

    print("Confusion matrix:")
    print("Rows = actual class; columns = predicted class")
    print("Columns: [other, secret]")
    print(confusion_matrix(y_test, predictions, labels=[0, 1]))
    print()

    print(classification_report(
        y_test,
        predictions,
        target_names=["other", "secret"],
        zero_division=0,
    ))

    joblib.dump(model, MODEL_PATH)
    print(f"Saved trained model to: {MODEL_PATH}")


if __name__ == "__main__":
    main()
