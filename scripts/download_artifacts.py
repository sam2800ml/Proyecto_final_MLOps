"""Descarga los artefactos desde S3 (lo usa la etapa `test` del pipeline).
"""
import os
import boto3

S3_BUCKET = os.environ["S3_BUCKET"]
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
MODEL_KEY = os.getenv("MODEL_KEY", "model.onnx")
TEST_DATA_KEY = os.getenv("TEST_DATA_KEY", "iris_test.csv")
MODEL_PATH = os.getenv("MODEL_PATH", "model.onnx")
TEST_DATA_PATH = os.getenv("TEST_DATA_PATH", "iris_test.csv")


def main():
    s3 = boto3.client("s3", region_name=AWS_REGION)
    s3.download_file(S3_BUCKET, MODEL_KEY, MODEL_PATH)
    s3.download_file(S3_BUCKET, TEST_DATA_KEY, TEST_DATA_PATH)
    print(f"Descargado {MODEL_KEY} -> {MODEL_PATH}")
    print(f"Descargado {TEST_DATA_KEY} -> {TEST_DATA_PATH}")


if __name__ == "__main__":
    main()
