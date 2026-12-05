FROM nginx:1.28-alpine

# OpenSSL is only used to create a localhost development certificate when no
# trusted certificate has been mounted at /etc/nginx/certs.
RUN apk add --no-cache openssl

COPY nginx/gateway.conf.template /etc/nginx/templates/default.conf.template
COPY nginx/10-create-development-certificate.sh /docker-entrypoint.d/10-create-development-certificate.sh
RUN chmod +x /docker-entrypoint.d/10-create-development-certificate.sh

