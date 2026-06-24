"""
autoscaler.py — Custom Autoscaler for ResNet18 Inference System
CloudSS26 Group 17

How it works:
- Every few seconds, queries Prometheus for the current request queue length
- Based on queue length, decides how many model pods are needed
- Tells Kubernetes to scale the model-deployment up or down
- Logs all decisions with timestamps for comparison with HPA
"""

import time
import requests
import logging
from datetime import datetime
from kubernetes import client, config

# ──────────────────────────────────────────────
# CONFIGURATION — change these if needed
# ──────────────────────────────────────────────

# How often the autoscaler checks and acts (seconds)
POLL_INTERVAL = 5

# Prometheus address (inside Kubernetes cluster)
PROMETHEUS_URL = "http://prometheus-server:80"

# The Kubernetes deployment we are scaling
DEPLOYMENT_NAME = "model-deployment"
NAMESPACE = "default"

# Min and max number of model pods allowed
MIN_REPLICAS = 1
MAX_REPLICAS = 10

# Scaling thresholds (based on queue length)
# If queue > SCALE_UP_THRESHOLD → add more pods
# If queue < SCALE_DOWN_THRESHOLD → remove pods
SCALE_UP_THRESHOLD = 5    # queue too long → scale up
SCALE_DOWN_THRESHOLD = 2  # queue short → scale down

# How many pods to add/remove at a time
SCALE_UP_STEP = 2
SCALE_DOWN_STEP = 1

# Cooldown period — wait this many seconds before scaling again
# Prevents rapid up-down flapping
COOLDOWN_SECONDS = 15

# ──────────────────────────────────────────────
# LOGGING SETUP
# ──────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [AUTOSCALER] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
log = logging.getLogger(__name__)


# ──────────────────────────────────────────────
# PROMETHEUS QUERY
# ──────────────────────────────────────────────

def get_queue_length():
    """
    Queries Prometheus for the current request queue length.
    The dispatcher exposes this metric as 'request_queue_length'.
    Returns the queue length as a float, or None if query fails.
    """
    try:
        # Prometheus HTTP API — instant query
        response = requests.get(
            f"{PROMETHEUS_URL}/api/v1/query",
            params={"query": "request_queue_length"},
            timeout=5
        )
        response.raise_for_status()
        data = response.json()

        # Parse the result
        results = data.get("data", {}).get("result", [])
        if not results:
            log.warning("Prometheus returned no data for 'request_queue_length'")
            return None

        # Value is a [timestamp, value] pair — we want index 1
        queue_length = float(results[0]["value"][1])
        return queue_length

    except requests.exceptions.ConnectionError:
        log.error("Cannot connect to Prometheus at %s", PROMETHEUS_URL)
        return None
    except Exception as e:
        log.error("Error querying Prometheus: %s", e)
        return None


# ──────────────────────────────────────────────
# KUBERNETES SCALING
# ──────────────────────────────────────────────

def get_current_replicas(apps_v1):
    """
    Gets the current number of running model pods from Kubernetes.
    """
    try:
        deployment = apps_v1.read_namespaced_deployment(
            name=DEPLOYMENT_NAME,
            namespace=NAMESPACE
        )
        return deployment.spec.replicas
    except Exception as e:
        log.error("Error reading deployment: %s", e)
        return None


def scale_deployment(apps_v1, new_replicas):
    """
    Tells Kubernetes to set the model-deployment to new_replicas pods.
    """
    try:
        # Patch only the replicas field
        body = {"spec": {"replicas": new_replicas}}
        apps_v1.patch_namespaced_deployment_scale(
            name=DEPLOYMENT_NAME,
            namespace=NAMESPACE,
            body=body
        )
        log.info("Scaled %s to %d replicas", DEPLOYMENT_NAME, new_replicas)
        return True
    except Exception as e:
        log.error("Error scaling deployment: %s", e)
        return False


# ──────────────────────────────────────────────
# SCALING DECISION LOGIC
# ──────────────────────────────────────────────

def decide_replicas(current_replicas, queue_length):
    """
    Core autoscaler logic — decides how many pods we need.

    Rules:
    - Queue too long (> SCALE_UP_THRESHOLD)   → scale up by SCALE_UP_STEP
    - Queue short   (< SCALE_DOWN_THRESHOLD)  → scale down by SCALE_DOWN_STEP
    - Queue normal                            → keep same
    
    Always stays within MIN_REPLICAS and MAX_REPLICAS.
    """
    if queue_length > SCALE_UP_THRESHOLD:
        new_replicas = current_replicas + SCALE_UP_STEP
        reason = f"Queue length {queue_length} > threshold {SCALE_UP_THRESHOLD} → scaling UP"
    elif queue_length < SCALE_DOWN_THRESHOLD:
        new_replicas = current_replicas - SCALE_DOWN_STEP
        reason = f"Queue length {queue_length} < threshold {SCALE_DOWN_THRESHOLD} → scaling DOWN"
    else:
        new_replicas = current_replicas
        reason = f"Queue length {queue_length} is normal → no change"

    # Clamp within allowed range
    new_replicas = max(MIN_REPLICAS, min(MAX_REPLICAS, new_replicas))

    return new_replicas, reason


# ──────────────────────────────────────────────
# MAIN LOOP
# ──────────────────────────────────────────────

def main():
    log.info("Starting custom autoscaler...")
    log.info("Target deployment: %s | Namespace: %s", DEPLOYMENT_NAME, NAMESPACE)
    log.info("Replicas range: %d – %d | Poll interval: %ds", MIN_REPLICAS, MAX_REPLICAS, POLL_INTERVAL)

    # Load Kubernetes config
    # Inside cluster → use in-cluster config
    # Outside cluster (local testing) → use your kubeconfig file
    try:
        config.load_incluster_config()
        log.info("Loaded in-cluster Kubernetes config")
    except config.ConfigException:
        config.load_kube_config()
        log.info("Loaded local kubeconfig")

    apps_v1 = client.AppsV1Api()

    # Track last time we scaled (for cooldown)
    last_scale_time = 0

    # Main loop — runs forever
    while True:
        try:
            now = time.time()

            # Step 1 — Get current queue length from Prometheus
            queue_length = get_queue_length()
            if queue_length is None:
                log.warning("Skipping this cycle — could not get queue length")
                time.sleep(POLL_INTERVAL)
                continue

            # Step 2 — Get current replica count from Kubernetes
            current_replicas = get_current_replicas(apps_v1)
            if current_replicas is None:
                log.warning("Skipping this cycle — could not get replica count")
                time.sleep(POLL_INTERVAL)
                continue

            log.info("Queue length: %.1f | Current replicas: %d", queue_length, current_replicas)

            # Step 3 — Decide how many replicas we need
            new_replicas, reason = decide_replicas(current_replicas, queue_length)
            log.info("Decision: %s", reason)

            # Step 4 — Scale if needed AND cooldown has passed
            if new_replicas != current_replicas:
                time_since_last_scale = now - last_scale_time
                if time_since_last_scale < COOLDOWN_SECONDS:
                    remaining = COOLDOWN_SECONDS - time_since_last_scale
                    log.info("Cooldown active — waiting %.1fs before scaling", remaining)
                else:
                    success = scale_deployment(apps_v1, new_replicas)
                    if success:
                        last_scale_time = now
            else:
                log.info("No scaling needed")

        except Exception as e:
            log.error("Unexpected error in main loop: %s", e)

        # Wait before next check
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
