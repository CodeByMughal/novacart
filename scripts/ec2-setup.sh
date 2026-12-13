#!/usr/bin/env bash
# =====================================================================
#  One-time setup of the AWS EC2 instance (Ubuntu 24.04, t3.xlarge, 40 GB).
#  Run as the "ubuntu" user:   bash scripts/ec2-setup.sh
#
#  Read each block before running it: knowing what each command does is
#  part of the viva. If any download URL has changed, copy the current
#  command from the tool's official install page (linked in each block).
# =====================================================================
set -euo pipefail

echo "== 1. System update =="
sudo apt-get update -y && sudo apt-get upgrade -y
sudo apt-get install -y ca-certificates curl gnupg git unzip python3-pip python3-venv conntrack

echo "== 2. Docker Engine (https://docs.docker.com/engine/install/ubuntu/) =="
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu

echo "== 3. Java + Jenkins LTS (https://www.jenkins.io/doc/book/installing/linux/) =="
sudo apt-get install -y fontconfig openjdk-21-jre
# If apt reports a key error, the Jenkins signing key has changed:
# copy the current two lines from the Jenkins page above instead of these.
sudo wget -O /etc/apt/keyrings/jenkins-keyring.asc https://pkg.jenkins.io/debian-stable/jenkins.io-2023.key
echo "deb [signed-by=/etc/apt/keyrings/jenkins-keyring.asc] https://pkg.jenkins.io/debian-stable binary/" \
  | sudo tee /etc/apt/sources.list.d/jenkins.list > /dev/null
sudo apt-get update -y && sudo apt-get install -y jenkins
# Jenkins runs as user "jenkins": it must be allowed to use Docker.
sudo usermod -aG docker jenkins
sudo systemctl enable --now jenkins

echo "== 4. kubectl (https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/) =="
K8S_VER=$(curl -L -s https://dl.k8s.io/release/stable.txt)
curl -LO "https://dl.k8s.io/release/${K8S_VER}/bin/linux/amd64/kubectl"
sudo install -m 0755 kubectl /usr/local/bin/kubectl && rm kubectl

echo "== 5. Minikube (https://minikube.sigs.k8s.io/docs/start/) =="
curl -LO https://storage.googleapis.com/minikube/releases/latest/minikube-linux-amd64
sudo install minikube-linux-amd64 /usr/local/bin/minikube && rm minikube-linux-amd64

echo "== 6. Helm (https://helm.sh/docs/intro/install/) =="
curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash

echo "== 7. Locust for load tests =="
sudo pip3 install --break-system-packages locust

echo "== 8. Restart Jenkins so it picks up the docker group =="
sudo systemctl restart jenkins

echo "== 9. Start Minikube AS THE JENKINS USER (so the pipeline can use kubectl) =="
# Size Minikube from this machine: all CPUs, and RAM minus ~3 GB left for Jenkins and builds.
# t3.xlarge (4 vCPU, 16 GB) -> 4 CPUs, 8 GB.  t3.large (2 vCPU, 8 GB) -> 2 CPUs, ~5 GB.
# Override if needed:  MK_CPUS=2 MK_MEM=5000 bash scripts/ec2-setup.sh
TOTAL_MB=$(free -m | awk '/^Mem:/{print $2}')
MK_CPUS="${MK_CPUS:-$(nproc)}"
MK_MEM="${MK_MEM:-$(( TOTAL_MB - 3072 > 8192 ? 8192 : TOTAL_MB - 3072 ))}"
echo "Minikube will use ${MK_CPUS} CPUs and ${MK_MEM} MB RAM"
sudo -iu jenkins minikube start --driver=docker --cpus="${MK_CPUS}" --memory="${MK_MEM}m" --disk-size=20g
sudo -iu jenkins minikube addons enable metrics-server
sudo -iu jenkins kubectl get nodes

echo "== 10. Let the ubuntu user use the same cluster (for demos from your SSH session) =="
# Simplest: run demo commands as jenkins:  sudo -iu jenkins bash   then cd to your repo clone.

echo
echo "Done."
echo "Jenkins:  http://<elastic-ip>:8080"
echo "Initial admin password:"
sudo cat /var/lib/jenkins/secrets/initialAdminPassword
echo "Log out and back in so 'ubuntu' gets the docker group."
