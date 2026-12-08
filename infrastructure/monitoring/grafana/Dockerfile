FROM alpine:latest

RUN apk add --no-cache grafana wget \
    && mkdir -p /var/lib/grafana /var/log/grafana /etc/grafana/provisioning/datasources /etc/grafana/provisioning/dashboards /etc/grafana/provisioning/dashboards-json \
    && chown -R grafana:grafana /var/lib/grafana /var/log/grafana /etc/grafana /usr/share/grafana

ENV GF_PATHS_DATA=/var/lib/grafana \
    GF_PATHS_LOGS=/var/log/grafana \
    GF_PATHS_PROVISIONING=/etc/grafana/provisioning

COPY --chown=grafana:grafana provisioning /etc/grafana/provisioning

USER grafana
EXPOSE 3000

HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
    CMD wget -qO- http://127.0.0.1:3000/api/health >/dev/null || exit 1

CMD ["/usr/sbin/grafana-server", "--homepath=/usr/share/grafana", "--config=/usr/share/grafana/conf/defaults.ini"]
