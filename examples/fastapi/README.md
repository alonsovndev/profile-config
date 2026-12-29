# FastAPI deployment example

This demonstration validates settings before the server starts. It does not connect to
a database; the health endpoint confirms that startup configuration was successfully loaded
and validated. Credentials are never returned by the endpoint.

Run commands from the repository root.

## Local development

```bash
python -m pip install -e ".[pydantic]" -r examples/fastapi/requirements.txt
cp examples/fastapi/.env.example examples/fastapi/.env
APP_ENV=local python -m uvicorn examples.fastapi.app:app --port 8080
```

On Windows PowerShell, use `Copy-Item` instead of `cp`, and set `$env:APP_ENV = "local"`
before running Uvicorn.

Open <http://127.0.0.1:8080/health>. You should see `{"status":"ok","profile":"local"}`.
The local dotenv file is ignored by Git. For an actual application, never use the example
password. `APP_ENV` defaults to local in this example only.

## Docker Compose

The same Python code runs with the prod profile, dotenv disabled, and a mounted secret.
Create the disposable example credential (not a real database password):

```bash
mkdir -p examples/fastapi/secrets
printf '%s' 'disposable-example-only' > examples/fastapi/secrets/DB_PASSWORD
chmod 0444 examples/fastapi/secrets/DB_PASSWORD
docker compose -f examples/fastapi/compose.yml up --build --wait
curl http://127.0.0.1:8080/health
docker compose -f examples/fastapi/compose.yml down
rm -f examples/fastapi/secrets/DB_PASSWORD
```

The service runs as a non-root user. File permissions above are for the disposable
sample only; production secrets should be provisioned with permissions that allow the
service identity to read them and restrict unrelated users. No dotenv or secret files
are copied into the image. The Docker build is intentionally run from the repository
root via the Compose build context.

## Kubernetes

Build the example image from the repository root and make it available to your
cluster (load into a local cluster, or push to your authorized registry and replace the
image reference in the manifest).

```bash
docker build -t profileconf-example:local -f examples/fastapi/Dockerfile .
```

Provision a Kubernetes Secret named `profileconf-example-secret`, with a
`DB_PASSWORD` key, through your normal secret management workflow in the target
namespace before deploying. No real secret value is included in the manifests.
For a disposable demo, create a temporary example file again if you removed it after
the Docker test, and create the Secret from that file:

```bash
mkdir -p examples/fastapi/secrets
printf '%s' 'disposable-example-only' > examples/fastapi/secrets/DB_PASSWORD
kubectl create secret generic profileconf-example-secret --from-file=DB_PASSWORD=examples/fastapi/secrets/DB_PASSWORD
rm -f examples/fastapi/secrets/DB_PASSWORD
```

Do not use this sample credential for a real database.

```bash
kubectl apply -f examples/fastapi/kubernetes.yml
kubectl rollout status deployment/profileconf-example
kubectl port-forward service/profileconf-example 8080:8080
```

From a separate terminal, query `http://127.0.0.1:8080/health`. To clean up, stop
port-forwarding and run `kubectl delete -f examples/fastapi/kubernetes.yml`.
Delete the Secret separately only if it was created exclusively for this demo.

The ConfigMap supplies non-secret variables, while the Secret is mounted as a
read-only file. The library loads configuration once at startup; rotate secrets
using your deployment platform and restart the workload to reload settings.

## Tests

```bash
python -m pip install -e ".[pydantic]" -r examples/fastapi/requirements.txt pytest "httpx>=0.27,<1"
python -m pytest examples/fastapi/tests -q
```

These tests cover local and production startup, mounted secrets, invalid configuration
and missing credentials. The Kubernetes manifest is illustrative; it requires a cluster
and an available image to run.
