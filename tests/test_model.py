"""Pruebas unitarias del modelo (etapa `test` del pipeline).

Antes de correr estas pruebas, el pipeline descarga desde S3:
  - el modelo  -> MODEL_PATH        (por defecto model.onnx)
  - los datos  -> TEST_DATA_PATH    (por defecto iris_test.csv)
"""
import os
import csv

from app.model import IrisModel

MODEL_PATH = os.getenv("MODEL_PATH", "model.onnx")
TEST_DATA_PATH = os.getenv("TEST_DATA_PATH", "iris_test.csv")
ACCURACY_THRESHOLD = float(os.getenv("ACCURACY_THRESHOLD", "0.9"))


def _load_test_data():
    X, y = [], []
    with open(TEST_DATA_PATH) as f:
        for row in csv.DictReader(f):
            X.append([
                float(row["sepal_length"]),
                float(row["sepal_width"]),
                float(row["petal_length"]),
                float(row["petal_width"]),
            ])
            y.append(int(row["target"]))
    return X, y


def test_model_responde_con_input_definido():
    """Prueba 1: el modelo responde con datos de entrada definidos."""
    model = IrisModel(MODEL_PATH)
    label, probs = model.predict([5.1, 3.5, 1.4, 0.2])  # ejemplo clasico de setosa
    assert label in (0, 1, 2)
    if probs is not None:
        assert abs(sum(probs) - 1.0) < 1e-3  # las probabilidades suman ~1


def test_accuracy_no_baja_del_umbral():
    """Prueba 2: la metrica (accuracy) no cae por debajo del umbral definido."""
    model = IrisModel(MODEL_PATH)
    X, y = _load_test_data()
    preds = model.predict_batch(X)
    accuracy = sum(p == t for p, t in zip(preds, y)) / len(y)
    assert accuracy >= ACCURACY_THRESHOLD, (
        f"Accuracy {accuracy:.3f} por debajo del umbral {ACCURACY_THRESHOLD}"
    )
