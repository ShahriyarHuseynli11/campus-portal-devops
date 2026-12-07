FROM nginxinc/nginx-unprivileged:1.27-alpine

ARG APP_VERSION=v1.0.0
ENV APP_VERSION=${APP_VERSION} \
    BACKEND_UPSTREAM=http://backend-service.backend.svc.cluster.local:8000

LABEL org.opencontainers.image.title="campus-portal-frontend" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.description="Student Campus Portal Nginx Frontend"

USER root

RUN apk upgrade --no-cache && apk add --no-cache curl gettext

COPY src/ /usr/share/nginx/html/
COPY nginx.conf.template /etc/nginx/campus.conf.template
COPY docker-entrypoint.sh /docker-entrypoint.d/30-render-campus-nginx.sh

RUN sed -i 's/\r$//' /docker-entrypoint.d/30-render-campus-nginx.sh \
    && chmod +x /docker-entrypoint.d/30-render-campus-nginx.sh \
    && chown -R 101:101 /usr/share/nginx/html /etc/nginx/conf.d /etc/nginx/campus.conf.template

USER 101

EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8080/healthz || exit 1
