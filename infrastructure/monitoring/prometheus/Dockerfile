FROM alpine:latest

RUN apk add --no-cache prometheus wget \
    && mkdir -p /prometheus /etc/prometheus \
    && chown -R prometheus:prometheus /prometheus /etc/prometheus

COPY prometheus.yml /etc/prometheus/prometheus.yml

USER prometheus
EXPOSE 9090

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -qO- http://127.0.0.1:9090/-/healthy >/dev/null || exit 1

CMD ["/usr/bin/prometheus", "--config.file=/etc/prometheus/prometheus.yml", "--storage.tsdb.path=/prometheus"]
