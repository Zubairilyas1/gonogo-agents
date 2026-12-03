# Build from the repository root: docker build -f services/ui/Dockerfile -t gonogo-ui:<sha> .
FROM node:24.19.0-alpine AS build
WORKDIR /app
COPY services/ui/package.json services/ui/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY services/ui/ ./
# public/config.js is only the dev default; the container serves /tmp/config.js.
RUN npm run build && rm dist/config.js

# Non-root nginx (uid 101) on port 8080.
FROM nginxinc/nginx-unprivileged:1.27.3-alpine
# Base-image packages can lag security fixes (Trivy found CRITICAL openssl and libxml2 CVEs).
USER root
RUN apk upgrade --no-cache
USER 101
COPY services/ui/docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
COPY --chmod=755 services/ui/docker/40-config.sh /docker-entrypoint.d/40-config.sh
# Runs as uid 101 throughout; the web root stays root-owned and read-only.
EXPOSE 8080
