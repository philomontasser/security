#!/bin/sh
set -eu

CERT_DIR=/etc/nginx/certs
CERT="$CERT_DIR/recall.crt"
KEY="$CERT_DIR/recall.key"

mkdir -p "$CERT_DIR"

if [ ! -s "$CERT" ] || [ ! -s "$KEY" ]; then
    echo "generating a self-signed certificate for ${RECALL_HOSTNAME:-recall.university.local}"
    openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
        -keyout "$KEY" -out "$CERT" \
        -subj "/CN=${RECALL_HOSTNAME:-recall.university.local}" >/dev/null 2>&1
    chmod 600 "$KEY"
fi

exec nginx -g 'daemon off;'
