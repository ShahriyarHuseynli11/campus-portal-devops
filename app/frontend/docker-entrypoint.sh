#!/bin/sh
set -eu

export BACKEND_UPSTREAM="${BACKEND_UPSTREAM:-http://backend-service.backend.svc.cluster.local:8000}"
export APP_VERSION="${APP_VERSION:-v1.0.0}"
export POD_NAME="${POD_NAME:-$(hostname)}"
export NAMESERVER="$(awk '/^nameserver/{print $2; exit}' /etc/resolv.conf)"

if [ -z "${NAMESERVER}" ]; then
  export NAMESERVER="127.0.0.11"
fi

envsubst '${BACKEND_UPSTREAM} ${APP_VERSION} ${POD_NAME} ${NAMESERVER}' \
  < /etc/nginx/campus.conf.template \
  > /etc/nginx/conf.d/default.conf
