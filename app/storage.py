"""Acceso al bucket de S3.

Dos responsabilidades:
  1) descargar artefactos (modelo y datos de prueba) desde S3, y
  2) registrar cada prediccion como una nueva linea en
     predicciones_<APP_ENV>.txt dentro del bucket.

S3 no soporta "append" nativo, asi que se hace leer-modificar-escribir.
Es suficiente para una demo de bajo trafico.
"""
import os
import boto3
from botocore.exceptions import ClientError

AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
S3_BUCKET = os.getenv("S3_BUCKET", "")
APP_ENV = os.getenv("APP_ENV", "dev")

_s3 = boto3.client("s3", region_name=AWS_REGION)


def download_file(key: str, dest_path: str) -> None:
    """Descarga un objeto del bucket a una ruta local."""
    _s3.download_file(S3_BUCKET, key, dest_path)


def append_prediction(line: str) -> None:
    """Agrega una linea al archivo predicciones_<APP_ENV>.txt en el bucket."""
    key = f"predicciones_{APP_ENV}.txt"
    try:
        obj = _s3.get_object(Bucket=S3_BUCKET, Key=key)
        content = obj["Body"].read().decode("utf-8")
    except ClientError as e:
        if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
            content = ""  # el archivo aun no existe; se crea
        else:
            raise
    content += line + "\n"
    _s3.put_object(Bucket=S3_BUCKET, Key=key, Body=content.encode("utf-8"))
