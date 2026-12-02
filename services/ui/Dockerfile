# Build from the repository root: docker build -f services/ui/Dockerfile -t gonogo-ui:<sha> .
FROM node:24.19.0-alpine AS build
WORKDIR /app
COPY services/ui/package.json services/ui/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY services/ui/ ./
RUN npm run build

# Non-root nginx (uid 101) on port 8080.
FROM nginxinc/nginx-unprivileged:1.27.3-alpine
COPY services/ui/docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
COPY --chmod=755 services/ui/docker/40-config.sh /docker-entrypoint.d/40-config.sh
USER root
RUN chown 101 /usr/share/nginx/html  # so the start script may write config.js
USER 101
EXPOSE 8080
