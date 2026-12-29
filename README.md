# Bachat Goals: Secure Two-Tier App on Kubernetes (KIND on AWS EC2)

A savings-goal tracker built as a **two-tier application** (Flask web app + MySQL) and deployed on a **multi-node KIND Kubernetes cluster** running on a single **AWS EC2** instance. The project is a proof of concept for a fintech startup: cheap (no EKS), secure (Kubernetes Secrets, non-root container, database not exposed) and ready to scale (HPA and health probes).

![Bachat Goals running on Kubernetes](docs/screenshots/07-app-in-browser.png)

## Architecture

```
                 Internet
                    |
          EC2 public IP : 30007 (NodePort)
                    |
   +----------------+------------------ KIND cluster "two-tier" -----------------+
   |  namespace: flask-app                      namespace: mysql-db              |
   |  Flask + gunicorn (2-5 pods, HPA)  --->    MySQL 8.4 (1 pod, ClusterIP)     |
   |  Secret: flask-db-secret                   Secret: mysql-secret             |
   |                                            PV/PVC: 2Gi (data survives pods) |
   +-----------------------------------------------------------------------------+
```

| Layer | Technology |
|---|---|
| Web tier | Python 3.12, Flask, gunicorn, PyMySQL |
| Database tier | MySQL 8.4 with a PersistentVolume |
| Orchestration | Kubernetes v1.37 on KIND (1 control-plane + 2 workers) |
| Host | AWS EC2, Ubuntu 24.04 LTS, Docker 29 |
| Registry | Docker Hub (`shahid00777/flask-two-tier`) |

## What is implemented

- Two namespaces: `flask-app` and `mysql-db`
- Credentials in **Kubernetes Secrets** (random passwords created by `create-secrets.sh`, never in Git)
- Flask container runs as a **non-root user** (UID 10001)
- MySQL reachable only inside the cluster (ClusterIP); port 3306 is not opened in the security group
- **PersistentVolume + PVC** for MySQL data
- **Probes:** Flask `/ready` (readiness, checks the database) and `/healthz` (liveness); MySQL startup, readiness and liveness probes
- **HPA:** Flask scales from 2 to 5 replicas at 60% CPU
- CPU/memory requests and limits on both tiers

## Repository layout

```
.
|-- app/                      Flask app, Dockerfile, requirements.txt, templates/
|-- k8s-manifests/
|   |-- namespaces/           flask-app.yaml, mysql-db.yaml
|   |-- mysql-db/             deployment.yaml, service.yaml, pv.yaml
|   `-- flask-app/            deployment.yaml, service.yaml, hpa.yaml
|-- kind-config.yaml          KIND cluster definition (NodePort 30007 mapped)
|-- create-secrets.sh         creates both Secrets with random passwords
|-- docs/
|   |-- Deployment-Report.docx  full written report
|   `-- screenshots/            evidence images used below
`-- README.md
```

## Quick start

**1. EC2.** Ubuntu 22.04/24.04, at least 4 GB RAM and 20 GB disk. Security group: ports **22** and **30007**, source *My IP* only. Do not open 3306.

**2. Install Docker, kubectl and KIND**

```bash
sudo apt update && sudo apt install -y docker.io unzip git
sudo usermod -aG docker $USER && newgrp docker
curl -LO "https://dl.k8s.io/release/$(curl -Ls https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
sudo install -m 0755 kubectl /usr/local/bin/kubectl
curl -Lo kind https://kind.sigs.k8s.io/dl/latest/kind-linux-amd64
sudo install -m 0755 kind /usr/local/bin/kind
```

![Tool versions](docs/screenshots/01-tool-versions.png)

**3. Clone and create the cluster**

```bash
git clone https://github.com/shahid0777442/two-tier-app-bachat-app.git
cd two-tier-app-bachat-app
kind create cluster --name two-tier --config kind-config.yaml
kubectl get nodes
```

![KIND cluster nodes](docs/screenshots/02-kind-cluster-nodes.png)

**4. Build and load the image**

```bash
docker build -t flask-two-tier:v1 app
kind load docker-image flask-two-tier:v1 --name two-tier
```

**5. Namespaces and Secrets**

```bash
kubectl apply -f k8s-manifests/namespaces/
bash create-secrets.sh          # run once; the script refuses to overwrite existing Secrets
```

**6. Deploy MySQL first, then Flask**

```bash
kubectl apply -f k8s-manifests/mysql-db/
kubectl rollout status deploy/mysql -n mysql-db --timeout=300s
kubectl apply -f k8s-manifests/flask-app/
kubectl rollout status deploy/flask -n flask-app
kubectl get pods,svc -n flask-app
```

![Namespaces, Secrets and deployments](docs/screenshots/03-namespaces-secrets-deploy.png)

**7. Open the app**

```bash
curl -i http://localhost:30007/ready        # expect HTTP 200 "ready"
```

Browser: `http://<EC2_PUBLIC_IP>:30007`
(Alternative for a demo: `kubectl port-forward --address 0.0.0.0 svc/flask-service 5000:5000 -n flask-app`, then open port 5000 and allow it in the security group.)

![Service and readiness check](docs/screenshots/06-service-and-ready-check.png)

## Publishing the image to Docker Hub (used for the v2 rollout)

```bash
docker login -u <dockerhub-user>      # use an access token as the password
docker build -t <dockerhub-user>/flask-two-tier:v2 app
docker push <dockerhub-user>/flask-two-tier:v2
kubectl set image deployment/flask flask=<dockerhub-user>/flask-two-tier:v2 -n flask-app
kubectl rollout status deployment/flask -n flask-app
```

## Troubleshooting log (real issues from this deployment)

| Symptom | Cause | Fix |
|---|---|---|
| `docker push` fails: `insufficient_scope` | Not logged in to Docker Hub | `docker login` with an access token |
| New Flask pod in `CrashLoopBackOff`, rollout times out | The Dockerfile started `python app.py` instead of gunicorn | Use the gunicorn `CMD` and rebuild |
| gunicorn: `Permission denied: '/home/appuser'` | Non-root user had no home directory | `RUN useradd -m -u 10001 appuser` in the Dockerfile |
| `/ready` returns 503 `database not ready` | MySQL pod was still starting after a restart | Wait for the MySQL pod to be Ready |
| `create-secrets.sh`: secret already exists | Script was run twice | Expected; delete the Secrets first only if you want new passwords |

![CrashLoopBackOff](docs/screenshots/04-crashloopbackoff.png)

![Fix and successful rollout](docs/screenshots/05-fix-v2-rollout.png)

Kubernetes kept the two old pods serving traffic while the new pod was failing, so the failed update caused no downtime.

## Autoscaling test (to do)

The HPA needs Metrics Server, which is not part of KIND by default:

```bash
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
kubectl patch deploy metrics-server -n kube-system --type=json \
  -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
kubectl get hpa -n flask-app
```

`--kubelet-insecure-tls` is for this KIND proof of concept only. Generate load with:

```bash
kubectl run load -n flask-app --rm -it --image=busybox -- sh -c 'while true; do wget -qO- http://flask-service:5000/ >/dev/null; done'
kubectl get hpa,pods -n flask-app -w     # in a second terminal
```

*Status: the HPA object is deployed; the load test is not yet captured as evidence.*

## Limitations

- One EC2 instance is not real high availability, and MySQL has a single replica.
- Kubernetes Secrets are only base64-encoded by default. Production: encryption at rest or AWS Secrets Manager.
- The app has no login, CSRF protection or HTTPS, so keep ports 5000/30007 restricted to your own IP.
- Production path: Amazon EKS + RDS + AWS Secrets Manager.

## Cleanup

```bash
kind delete cluster --name two-tier
```

Then terminate the EC2 instance in the AWS console (deleting the cluster also deletes the database data).

## Report

The full written report with all steps and results is in [`docs/Deployment-Report.docx`](docs/Deployment-Report.docx).
