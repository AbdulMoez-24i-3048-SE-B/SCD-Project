# Build from the repository root: docker build -f services/ui/Dockerfile -t ui:<sha> .
FROM node:20.18.1-alpine AS build
WORKDIR /app
COPY services/ui/package.json services/ui/package-lock.json ./
RUN npm ci --no-audit --no-fund --ignore-scripts
COPY services/ui/ ./
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.30.6-alpine
USER root
# Picks up Alpine security fixes published after the base image was built (brotli)
RUN apk upgrade --no-cache
COPY services/ui/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
COPY --chmod=755 services/ui/docker-entrypoint.sh /docker-entrypoint-ui.sh
# The entrypoint rewrites config.js at start, so the web root must be writable by the nginx user.
RUN chown -R 101:101 /usr/share/nginx/html
USER 101
EXPOSE 8080
ENTRYPOINT ["/docker-entrypoint-ui.sh"]
