"""Carga del modelo ONNX e inferencia con onnxruntime.

El modelo NO vive en el repositorio: se descarga desde el bucket de S3
(en CI/CD durante el build) y se coloca en MODEL_PATH dentro del contenedor.
"""
import numpy as np
import onnxruntime as ort

# Etiquetas del dataset Iris
CLASSES = ["setosa", "versicolor", "virginica"]


class IrisModel:
    def __init__(self, path: str):
        # Sesion de inferencia. Solo CPU (suficiente para este modelo).
        self.session = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name

    def predict(self, features):
        """Predice una sola muestra (lista de 4 floats).

        Devuelve (label:int, probabilities:list[float] | None).
        """
        X = np.array([features], dtype=np.float32)
        outputs = self.session.run(None, {self.input_name: X})
        label = int(outputs[0][0])
        probs = outputs[1][0].tolist() if len(outputs) > 1 else None
        return label, probs

    def predict_batch(self, X):
        """Predice un lote. X es una lista de listas de 4 floats."""
        X = np.array(X, dtype=np.float32)
        outputs = self.session.run(None, {self.input_name: X})
        return [int(label) for label in outputs[0]]
