# Jenkins for gonogo-agents: LTS + Docker CLI (builds via the host's Docker socket),
# kubectl (deploys to the kind cluster) and Python (eval baseline check).
FROM jenkins/jenkins:2.479.1-lts-jdk17

USER root
ARG KUBECTL_VERSION=v1.31.0
RUN apt-get update \
 && apt-get install -y --no-install-recommends docker.io python3 curl ca-certificates \
 && curl -fsSLo /usr/local/bin/kubectl \
      "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/amd64/kubectl" \
 && chmod +x /usr/local/bin/kubectl \
 && rm -rf /var/lib/apt/lists/*

USER jenkins
COPY plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt
