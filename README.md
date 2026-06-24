# CloudSS26 - ResNet18 Autoscaling System
## Group 17

## System Components
- **model/**: ResNet18 image classification server (port 8001)
- **dispatcher/**: Request queue and load balancer (port 5000, metrics port 8000)
- **autoscaler/**: Custom Python autoscaler (scales model pods based on queue length)
- **manifests/**: Kubernetes deployment configs

## How to Run

### Prerequisites
- Docker
- Minikube
- kubectl
- Helm

### Steps
```bash
# 1. Start minikube
minikube start

# 2. Build images
docker build -t resnet-inference:v1 ./model
docker build -t resnet-dispatcher:v1 ./dispatcher
docker build -t resnet-autoscaler:v1 ./autoscaler

# 3. Load images into minikube
minikube image load resnet-inference:v1
minikube image load resnet-dispatcher:v1
minikube image load resnet-autoscaler:v1

# 4. Install Prometheus
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm install prometheus prometheus-community/prometheus

# 5. Deploy everything
kubectl apply -f manifests/model-deployment.yaml
kubectl apply -f manifests/dispatcher-deployment.yaml
kubectl apply -f manifests/autoscaler-deployment.yaml

# 6. Watch autoscaler
kubectl logs deployment/autoscaler-deployment -f
```

## Custom Autoscaler Logic
- Polls Prometheus every 5 seconds for `request_queue_length`
- Queue > 5 → scale UP by 2 pods
- Queue < 2 → scale DOWN by 1 pod
- Min pods: 1, Max pods: 10
- Cooldown: 15 seconds between scaling actions

## HPA Comparison
```bash
kubectl autoscale deployment model-deployment --cpu-percent=50 --min=1 --max=10
kubectl get hpa
```
