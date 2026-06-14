FROM python:3.11-slim

WORKDIR /app

# Dependencias de runtime (ligeras: sin scikit-learn ni skl2onnx)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Codigo de la aplicacion
COPY app/ ./app/

# El modelo se descarga del bucket en el pipeline ANTES del build
# y se coloca en la raiz del contexto de build. Aqui solo se copia.
COPY model.onnx ./model.onnx

EXPOSE 80

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "80"]
