# Bachat Goals: Two-Tier Flask + MySQL on KIND (EC2)

## 1. EC2
Ubuntu 22.04 (ya 24.04), t2.medium, 20 GB disk.
Security group: 22 aur 30007, dono sirf "My IP". 3306 open NA karen.
    ssh -i mykey.pem ubuntu@<EC2_PUBLIC_IP>

## 2. Docker, kubectl, KIND
    sudo apt update && sudo apt install -y docker.io unzip
    sudo usermod -aG docker $USER && newgrp docker
    curl -LO "https://dl.k8s.io/release/$(curl -Ls https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
    sudo install -m 755 kubectl /usr/local/bin/kubectl
    curl -Lo kind https://kind.sigs.k8s.io/dl/latest/kind-linux-amd64
    sudo install -m 755 kind /usr/local/bin/kind

## 3. Project EC2 par le jayen (apne computer se)
    scp -i mykey.pem two-tier-app-bachat-app.zip ubuntu@<EC2_PUBLIC_IP>:~
EC2 par: `unzip two-tier-app-bachat-app.zip && cd two-tier-app-bachat-app`

## 4. Cluster
    kind create cluster --name two-tier --config kind-config.yaml
    kubectl get nodes

## 5. Image
    docker build -t flask-two-tier:v1 app
    kind load docker-image flask-two-tier:v1 --name two-tier

## 6. Namespaces aur Secrets
    kubectl apply -f k8s-manifests/namespaces/
    bash create-secrets.sh

## 7. Deploy
    kubectl apply -f k8s-manifests/mysql-db/
    kubectl rollout status deploy/mysql -n mysql-db --timeout=300s
    kubectl apply -f k8s-manifests/flask-app/
    kubectl get pods,svc -n flask-app
Browser: http://<EC2_PUBLIC_IP>:30007

## 8. Metrics Server (HPA ke liye)
    kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
    kubectl patch deploy metrics-server -n kube-system --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
    kubectl get hpa -n flask-app
`--kubelet-insecure-tls` sirf KIND PoC ke liye hai.

## 9. Test
Load (Ctrl+C se band karen):
    kubectl run load -n flask-app --rm -it --image=busybox -- sh -c 'while true; do wget -qO- http://flask-service:5000/ >/dev/null; done'
Dusre terminal mein: `kubectl get hpa,pods -n flask-app -w`
(Agar CPU 60% se upar na jaye to do-teen load pods alag naam se chalayen.)

Persistence: ek goal add karen, phir
    kubectl delete pod -n mysql-db -l app=mysql
Pod wapas aane par data mojood hona chahiye.

## 10. CI/CD (GitHub Actions)
1. PRIVATE repo banayen aur yeh project push karen.
2. Repo > Settings > Actions > Runners > New self-hosted runner (Linux). Di hui commands EC2 par ubuntu user se chalayen, phir `sudo ./svc.sh install && sudo ./svc.sh start`.
3. `main` par har push se build aur deploy hoga.

## Troubleshooting
    kubectl describe pod <pod> -n <namespace>
    kubectl logs <pod> -n <namespace>

## Cleanup
    kind delete cluster --name two-tier
Phir AWS console se EC2 terminate karen (cluster delete karne se data bhi khatam).

## PoC ki limitations
- Ek EC2 = asal high availability nahi. MySQL ka sirf 1 replica hai.
- App mein login, CSRF protection aur HTTPS nahi, is liye port 30007 public na karen.
- K8s Secrets sirf base64 hote hain, default mein encrypted nahi.
- Production ke liye: EKS + RDS + AWS Secrets Manager.
