# Guía de despliegue paso a paso (AWS: ECR + ECS + EC2)

Esta guía te lleva desde cero hasta tener los dos endpoints (`dev` y `prod`)
funcionando y actualizándose automáticamente con cada `push`.

> **Regla de oro:** los nombres deben coincidir EXACTO con los del
> `.github/workflows/deploy.yml`. Si cambias un nombre, cámbialo en ambos lados.
>
> | Recurso | Nombre exacto |
> |---|---|
> | Región | `us-east-1` |
> | Repositorio ECR | `modelo-onnx` |
> | Cluster ECS | `modelo-cluster` |
> | Servicio dev | `modelo-dev-svc` |
> | Servicio prod | `modelo-prod-svc` |
> | Contenedor | `modelo-app` |

Para los comandos de abajo, define primero estas variables (cámbialas por las tuyas):

```bash
export AWS_REGION=us-east-1
export S3_BUCKET=tusnombre-modelos-mlops
export ACCOUNT_ID=123456789012        # tu ID de cuenta de AWS (12 digitos)
export ECR=$ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/modelo-onnx
```

---

## Fase 0 — Requisitos

- Cuenta de AWS (ojo con el free tier, ver "Costos" al final).
- El repositorio ya subido a GitHub.
- (Opcional pero recomendado) AWS CLI instalado y configurado: `aws configure`.
  Si no, puedes hacer casi todo desde la consola web.

---

## Fase 1 — Crear el bucket S3

Consola: S3 → Create bucket → nombre único → región `us-east-1` → crear.

CLI:
```bash
aws s3 mb s3://$S3_BUCKET --region $AWS_REGION
```

---

## Fase 2 — Sembrar el bucket (Colab)

Abre el notebook `entrenar_modelo_iris.ipynb` en Colab, pon tu `S3_BUCKET` y
ejecútalo. Al terminar deben existir en el bucket:

- `model.onnx`
- `iris_test.csv`

Verifica:
```bash
aws s3 ls s3://$S3_BUCKET/
```

---

## Fase 3 — Crear el repositorio ECR

Consola: ECR → Create repository → privado → nombre `modelo-onnx`.

CLI:
```bash
aws ecr create-repository --repository-name modelo-onnx --region $AWS_REGION
```

---

## Fase 4 — Permisos (IAM)

### 4a. Usuario para GitHub Actions

Crea un usuario IAM (acceso programático). Para un proyecto de clase, adjúntale
estas políticas administradas (son amplias; en producción se acotan):

- `AmazonEC2ContainerRegistryPowerUser`
- `AmazonECS_FullAccess`
- `AmazonS3FullAccess`

Genera una **Access key** y guarda el `Access key ID` y el `Secret`.

### 4b. Rol para la instancia EC2

Crea un rol IAM para EC2 (caso de uso: "EC2") con:

- `AmazonEC2ContainerServiceforEC2Role` (registrarse en el cluster + bajar de ECR)
- Una política de S3 sobre tu bucket. Inline policy de ejemplo:

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["s3:GetObject", "s3:PutObject"],
    "Resource": "arn:aws:s3:::tusnombre-modelos-mlops/*"
  }]
}
```

Llámalo, por ejemplo, `ecsModeloInstanceRole`. El contenedor usará estos
permisos (a través del perfil de la instancia) para escribir los `.txt`.

---

## Fase 5 — Cluster ECS + instancia EC2

La forma más simple es la consola, porque la layout de ECS empuja Fargate y hay
que elegir bien las opciones.

**Consola (recomendado):**
1. ECS → Clusters → Create cluster.
2. Nombre: `modelo-cluster`.
3. Infrastructure: elige **Amazon EC2 instances** (NO Fargate).
4. Tipo de instancia: `t2.micro`. Cantidad: 1.
5. AMI: la **ECS-optimized** (Amazon Linux 2023).
6. IAM instance role: `ecsModeloInstanceRole` (el de la Fase 4b).
7. Security group: el de la Fase 6 (créalo antes o edítalo después).
8. Crear.

**Alternativa CLI** (cluster vacío + EC2 manual):
```bash
aws ecs create-cluster --cluster-name modelo-cluster --region $AWS_REGION
```
Luego lanza una EC2 con la AMI ECS-optimized, el perfil de instancia
`ecsModeloInstanceRole`, el security group, y este **user data** para que se una
al cluster:
```bash
#!/bin/bash
echo "ECS_CLUSTER=modelo-cluster" >> /etc/ecs/ecs.config
```

Verifica que la instancia aparece registrada:
```bash
aws ecs list-container-instances --cluster modelo-cluster --region $AWS_REGION
```

---

## Fase 6 — Security group

En el security group de la instancia EC2, agrega reglas de entrada (inbound):

| Tipo | Puerto | Origen |
|---|---|---|
| Custom TCP | 8000 | 0.0.0.0/0 (prod) |
| Custom TCP | 8001 | 0.0.0.0/0 (dev) |
| SSH | 22 | tu IP (opcional, para depurar) |

> Abrir a `0.0.0.0/0` es aceptable para una demo. En producción se restringe.

---

## Fase 7 — Arranque: imagen, task definitions y servicios

Aquí está el "huevo y la gallina": para crear un servicio necesitas una task
definition con una imagen real, pero la imagen la produce el pipeline. Se
resuelve haciendo el primer build a mano UNA vez.

### 7a. Construir y subir una primera imagen

```bash
# Login en ECR
aws ecr get-login-password --region $AWS_REGION \
  | docker login --username AWS --password-stdin $ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com

# El Dockerfile necesita model.onnx en el contexto
aws s3 cp s3://$S3_BUCKET/model.onnx ./model.onnx

# Build + push
docker build -t $ECR:bootstrap .
docker push $ECR:bootstrap
```

### 7b. Registrar las dos task definitions con esa imagen

```bash
sed "s#PLACEHOLDER_IMAGE#$ECR:bootstrap#" aws/task-def-dev.json  > /tmp/td-dev.json
sed "s#PLACEHOLDER_IMAGE#$ECR:bootstrap#" aws/task-def-prod.json > /tmp/td-prod.json

aws ecs register-task-definition --cli-input-json file:///tmp/td-dev.json  --region $AWS_REGION
aws ecs register-task-definition --cli-input-json file:///tmp/td-prod.json --region $AWS_REGION
```

### 7c. Crear los dos servicios

```bash
aws ecs create-service --cluster modelo-cluster --service-name modelo-dev-svc \
  --task-definition modelo-dev --desired-count 1 --launch-type EC2 --region $AWS_REGION

aws ecs create-service --cluster modelo-cluster --service-name modelo-prod-svc \
  --task-definition modelo-prod --desired-count 1 --launch-type EC2 --region $AWS_REGION
```

A partir de aquí, el pipeline se encarga de actualizar estos servicios solo.

---

## Fase 8 — Secrets en GitHub

Repo → Settings → Secrets and variables → Actions → New repository secret:

| Secret | Valor |
|---|---|
| `AWS_ACCESS_KEY_ID` | el de la Fase 4a |
| `AWS_SECRET_ACCESS_KEY` | el de la Fase 4a |
| `S3_BUCKET` | el nombre de tu bucket |

---

## Fase 9 — Disparar el pipeline

```bash
git checkout -b dev && git push -u origin dev     # -> despliega a dev (:8001)
git checkout -b prod && git push -u origin prod    # -> despliega a prod (:8000)
```

Ve a la pestaña **Actions** del repo y observa correr `test` y luego
`build-and-deploy`.

---

## Fase 10 — Verificar

Consigue la IP pública de la instancia EC2 (consola EC2). Luego:

```bash
EC2_IP=<ip_publica>

# dev
curl -X POST http://$EC2_IP:8001/predict -H "Content-Type: application/json" \
  -d '{"sepal_length":5.1,"sepal_width":3.5,"petal_length":1.4,"petal_width":0.2}'

# prod
curl -X POST http://$EC2_IP:8000/predict -H "Content-Type: application/json" \
  -d '{"sepal_length":6.3,"sepal_width":3.3,"petal_length":6.0,"petal_width":2.5}'
```

Y revisa que se estén registrando las predicciones:
```bash
aws s3 cp s3://$S3_BUCKET/predicciones_dev.txt -
aws s3 cp s3://$S3_BUCKET/predicciones_prod.txt -
```

---

## Cosas a tener en cuenta (errores comunes)

- **Nombres que no coinciden:** la causa #1 de fallos. Repo ECR, cluster,
  servicios, contenedor y región deben ser idénticos al `deploy.yml`.
- **El `.onnx` no va al repo:** está en `.gitignore`. Si el bucket no tiene el
  modelo, la etapa `test` falla al descargar.
- **Permiso de S3 en el rol de la EC2:** sin él, `/predict` responde pero no
  escribe los `.txt`. Si ves errores de credenciales en los logs del
  contenedor, es esto.
- **Memoria de la `t2.micro`:** 1 GB para los dos contenedores va justo. Si un
  servicio no logra arrancar una tarea ("unable to place task"), reduce a un
  servicio a la vez para la demo, o usa una `t3.small`.
- **Region consistente:** bucket, ECR, ECS y los secrets deben estar en la misma
  región.
- **Orden de arranque (Fase 7):** los servicios no existen hasta que los creas
  tú la primera vez. El pipeline los *actualiza*, no los *crea*.
- **Registro de predicciones:** se hace leer-modificar-escribir sobre S3 (S3 no
  tiene append nativo). Perfecto para la demo; menciónalo como limitación si te
  preguntan por concurrencia.
- **Logs para depurar:** si una tarea no arranca, mira los eventos del servicio
  en la consola de ECS y, si entras por SSH, `docker logs <container>` en la
  instancia.

---

## Costos / free tier

- La EC2 `t2.micro` y los servicios deberían caber en el free tier, pero los
  términos del free tier de AWS cambian con el tiempo: **verifica los términos
  vigentes** de tu cuenta.
- ECR cobra por almacenamiento de imágenes; EC2 cobra por horas encendidas.
- **Cuando termines la demo, apaga o elimina los recursos** (servicios ECS,
  instancia EC2, imágenes en ECR) para no acumular cargos.
