"""API FastAPI que sirve el modelo Iris.

Endpoints:
  GET  /         -> informacion del servicio
  GET  /health   -> healthcheck (lo usa ECS)
  POST /predict  -> prediccion + registro en predicciones_<APP_ENV>.txt
"""
import os
import json
import logging
from datetime import datetime, timezone

from fastapi import FastAPI
from pydantic import BaseModel

from app.model import IrisModel, CLASSES
from app import storage

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

APP_ENV = os.getenv("APP_ENV", "dev")
MODEL_PATH = os.getenv("MODEL_PATH", "model.onnx")

app = FastAPI(title=f"Iris ONNX API ({APP_ENV})", version="1.0.0")
model = IrisModel(MODEL_PATH)


class IrisInput(BaseModel):
    sepal_length: float
    sepal_width: float
    petal_length: float
    petal_width: float


@app.get("/")
def root():
    return {
        "service": "Iris ONNX API",
        "environment": APP_ENV,
        "endpoints": ["/health", "/predict"],
    }


@app.get("/health")
def health():
    return {"status": "ok", "environment": APP_ENV}


@app.post("/predict")
def predict(data: IrisInput):
    features = [
        data.sepal_length,
        data.sepal_width,
        data.petal_length,
        data.petal_width,
    ]
    label, probs = model.predict(features)
    class_name = CLASSES[label]

    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "environment": APP_ENV,
        "input": features,
        "prediction": label,
        "class_name": class_name,
        "probabilities": probs,
    }
    try:
        storage.append_prediction(json.dumps(record))
    except Exception as exc:  # no romper la respuesta si falla el registro
        logger.warning("No se pudo registrar la prediccion: %s", exc)

    return {"prediction": label, "class_name": class_name, "probabilities": probs}
