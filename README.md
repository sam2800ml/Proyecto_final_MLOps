# Sistema de despliegue automático de modelos (CI/CD en AWS)

Este repositorio implementa un sistema de **despliegue automático** para un
modelo de machine learning. Cuando se hace `push` a la rama `dev` o `prod`, un
pipeline de **GitHub Actions** prueba el modelo, construye un contenedor Docker
con una API que lo sirve y lo despliega a un endpoint en AWS (**ECR + ECS + EC2**).

El modelo de ejemplo es un clasificador **Iris** (predice la especie de una flor
a partir de 4 medidas), exportado a formato **ONNX**.

## Arquitectura

```
  git push (dev / prod)
          │
          ▼
  ┌───────────────────┐      lee modelo + datos
  │  Etapa: test      │ ───────────────────────────┐
  │  pytest           │                             │
  └───────────────────┘                             ▼
          │                                  ┌──────────────────────┐
          ▼                                  │  Bucket S3           │
  ┌───────────────────┐      lee modelo      │  · model.onnx        │
  │  Etapa: build/    │ ───────────────────► │  · iris_test.csv     │
  │  promote          │                      │  · predicciones_dev  │
  │  Docker → ECR     │                      │  · predicciones_prod │
  └───────────────────┘                      └──────────────────────┘
          │  despliega                                  ▲
          ▼                                             │ escribe cada predicción
  ┌───────────────────┐      ┌───────────────────┐      │
  │ ECS service dev   │      │ ECS service prod  │ ─────┘
  │ EC2 :8001         │      │ EC2 :8000         │
  └───────────────────┘      └───────────────────┘
          ▲                          ▲
          └──── usuario final (POST /predict) ────┘
```

Puntos clave del diseño:

- El archivo `.onnx` **no está en el repositorio** (ver `.gitignore`). Vive en
  S3 y se descarga durante el pipeline.
- Cada rama tiene su propio endpoint: `dev` en el puerto `8001` y `prod` en el
  `8000` de la misma instancia EC2.
- Cada llamada a `/predict` agrega una línea a `predicciones_dev.txt` o
  `predicciones_prod.txt` en S3, para monitoreo posterior.

## Estructura del repositorio

```
.
├── .github/workflows/deploy.yml   # Pipeline CI/CD (test + build/promote)
├── app/
│   ├── main.py                    # API FastAPI: /predict, /health
│   ├── model.py                   # Carga e inferencia del modelo ONNX
│   └── storage.py                 # S3: descarga artefactos y registra predicciones
├── tests/test_model.py            # Las 2 pruebas unitarias obligatorias
├── scripts/
│   ├── train_and_upload_model.py  # (1 vez) entrena, exporta a ONNX y sube a S3
│   └── download_artifacts.py      # (en CI) descarga modelo + datos desde S3
├── aws/
│   ├── task-def-dev.json          # Task definition de ECS (dev, puerto 8001)
│   └── task-def-prod.json         # Task definition de ECS (prod, puerto 8000)
├── Dockerfile
├── requirements.txt               # Dependencias de runtime (imagen Docker)
├── requirements-dev.txt           # + entrenamiento y pruebas
└── .env.example
```

## Puesta en marcha

### 1. Crear los recursos en AWS

- **S3**: un bucket (ej. `mi-bucket-modelos`).
- **ECR**: un repositorio llamado `modelo-onnx`.
- **EC2 + ECS**: una instancia EC2 (`t2.micro`, free tier) registrada en un
  cluster de ECS llamado `modelo-cluster`. La forma más simple es usar la AMI
  optimizada para ECS, o instalar el agente de ECS en la instancia.
- **Security group** de la EC2: abrir los puertos `8000` y `8001` (TCP).
- **IAM**: la instancia EC2 (o el task role) necesita permisos de lectura y
  escritura sobre el bucket de S3 (`s3:GetObject`, `s3:PutObject`).
- **Servicios de ECS**: crear dos servicios en el cluster, `modelo-dev-svc`
  (usando `task-def-dev.json`) y `modelo-prod-svc` (usando `task-def-prod.json`).

### 2. Configurar los secrets de GitHub

En *Settings → Secrets and variables → Actions*, agregar:

| Secret | Descripción |
|---|---|
| `AWS_ACCESS_KEY_ID` | Credencial de un usuario IAM con permisos sobre ECR, ECS y S3 |
| `AWS_SECRET_ACCESS_KEY` | Clave secreta de ese usuario |
| `S3_BUCKET` | Nombre del bucket (ej. `mi-bucket-modelos`) |

> Si tu región no es `us-east-1`, ajústala en `.github/workflows/deploy.yml` y en
> los nombres de recursos.

### 3. Sembrar el bucket (una sola vez, en local)

```bash
pip install -r requirements-dev.txt
export S3_BUCKET=mi-bucket-modelos
export AWS_REGION=us-east-1
python scripts/train_and_upload_model.py
```

Esto entrena el modelo, lo exporta a ONNX y sube `model.onnx` + `iris_test.csv`
al bucket.

### 4. Disparar el pipeline

```bash
git checkout -b dev
git push origin dev      # despliega a dev (endpoint :8001)
# ...y para producción:
git checkout -b prod
git push origin prod     # despliega a prod (endpoint :8000)
```

## ¿Qué hace el pipeline?

El pipeline (`deploy.yml`) corre en cada push a `dev` o `prod`, con dos etapas:

1. **test** — instala dependencias, descarga el modelo y los datos desde S3 y
   ejecuta `pytest`.
2. **build/promote** (solo si `test` pasa) — descarga el modelo del bucket,
   construye la imagen Docker, la sube a ECR y actualiza el servicio de ECS de
   la rama correspondiente, lo que refresca el endpoint con el nuevo contenedor.

### Las dos pruebas

- `test_model_responde_con_input_definido`: el modelo devuelve una clase válida
  para una entrada conocida y sus probabilidades suman ~1.
- `test_accuracy_no_baja_del_umbral`: la accuracy sobre los datos de prueba no
  cae por debajo de `ACCURACY_THRESHOLD` (0.9 por defecto).

## Usar el endpoint

```bash
curl -X POST http://<IP_PUBLICA_EC2>:8000/predict \
  -H "Content-Type: application/json" \
  -d '{"sepal_length": 5.1, "sepal_width": 3.5, "petal_length": 1.4, "petal_width": 0.2}'
# -> {"prediction": 0, "class_name": "setosa", "probabilities": [...]}
```

Cada llamada agrega una línea (en JSON) al archivo `predicciones_<env>.txt` del
bucket.

## Correr en local

```bash
pip install -r requirements-dev.txt
export S3_BUCKET=mi-bucket-modelos
python scripts/download_artifacts.py   # trae model.onnx y iris_test.csv
uvicorn app.main:app --reload --port 8000
```
