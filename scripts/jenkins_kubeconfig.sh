#!/usr/bin/env bash
# Writes ~/kubeconfig-jenkins.yaml (outside the repository, so it cannot be committed): the minikube
# kubeconfig with the API server address that the Jenkins container can reach on the "minikube" Docker
# network. Upload it as the Jenkins credential "minikube-kubeconfig" (Secret file), then delete it.
set -euo pipefail
ip=$(minikube ip)
out="$HOME/kubeconfig-jenkins.yaml"
kubectl config view --minify --flatten --context minikube \
  | sed -E "s#server: https://[^ ]+#server: https://$ip:8443#" > "$out"
echo "wrote $out (server https://$ip:8443)"
