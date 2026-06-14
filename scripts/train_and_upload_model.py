"""Entrena un modelo de Random Forest con el dataset Iris, lo exporta a ONNX y sube el modelo junto con los datos de prueba a S3.
"""
import os
import csv

import boto3
from sklearn.datasets import load_iris
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split
from skl2onnx import to_onnx

S3_BUCKET = os.environ["S3_BUCKET"]
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
MODEL_KEY = os.getenv("MODEL_KEY", "model.onnx")
TEST_DATA_KEY = os.getenv("TEST_DATA_KEY", "iris_test.csv")

COLUMNS = ["sepal_length", "sepal_width", "petal_length", "petal_width"]


def main():
    data = load_iris()
    X_train, X_test, y_train, y_test = train_test_split(
        data.data, data.target, test_size=0.3, random_state=42
    )

    clf = RandomForestClassifier(n_estimators=50, random_state=42)
    clf.fit(X_train, y_train)
    print(f"Accuracy en test: {clf.score(X_test, y_test):.3f}")

    # Exportar a ONNX (zipmap=False -> probabilidades como tensor simple).
    onnx_model = to_onnx(
        clf,
        X_train.astype("float32"),
        options={id(clf): {"zipmap": False}},
    )
    with open("model.onnx", "wb") as f:
        f.write(onnx_model.SerializeToString())

    # Guardar los datos de prueba con su etiqueta.
    with open("iris_test.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS + ["target"])
        for features, target in zip(X_test, y_test):
            writer.writerow(list(features) + [int(target)])

    # Subir ambos artefactos a S3.
    s3 = boto3.client("s3", region_name=AWS_REGION)
    s3.upload_file("model.onnx", S3_BUCKET, MODEL_KEY)
    s3.upload_file("iris_test.csv", S3_BUCKET, TEST_DATA_KEY)
    print(f"Subido s3://{S3_BUCKET}/{MODEL_KEY}")
    print(f"Subido s3://{S3_BUCKET}/{TEST_DATA_KEY}")


if __name__ == "__main__":
    main()
