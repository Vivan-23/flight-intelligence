#!/bin/sh
set -eu

certificate_dir=/etc/nginx/certs
certificate_file="$certificate_dir/tls.crt"
key_file="$certificate_dir/tls.key"

mkdir -p "$certificate_dir"

# In production, mount a trusted certificate and private key with these names.
# For local development, HTTPS remains testable without committing a secret.
if [ ! -s "$certificate_file" ] || [ ! -s "$key_file" ]; then
  openssl req -x509 -nodes -newkey rsa:2048 -days 30 \
    -subj "/CN=${GATEWAY_SERVER_NAME:-localhost}" \
    -keyout "$key_file" \
    -out "$certificate_file" >/dev/null 2>&1
  echo "Generated a self-signed development certificate for ${GATEWAY_SERVER_NAME:-localhost}."
fi
