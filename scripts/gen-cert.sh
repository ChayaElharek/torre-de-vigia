#!/usr/bin/env bash
# Certificado autoassinado, uso exclusivo do laboratorio. A chave nunca vai para o git.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p certs
rm -f certs/lab.key certs/lab.crt
openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 365 \
  -keyout certs/lab.key -out certs/lab.crt \
  -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
chmod 644 certs/lab.crt
chmod 600 certs/lab.key
sudo chown 101:101 certs/lab.key   # uid do usuario nginx dentro do container