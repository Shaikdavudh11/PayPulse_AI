FROM alpine:latest

RUN apk add --no-cache loki wget \
    && addgroup -S lokigroup && adduser -S -G lokigroup lokiuser \
    && mkdir -p /var/lib/loki /etc/loki \
    && chown -R lokiuser:lokigroup /var/lib/loki /etc/loki

COPY loki-config.yml /etc/loki/loki-config.yml

USER lokiuser
EXPOSE 3100

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -qO- http://127.0.0.1:3100/ready >/dev/null || exit 1

CMD ["/usr/bin/loki", "-config.file=/etc/loki/loki-config.yml"]
