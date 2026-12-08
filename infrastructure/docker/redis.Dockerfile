FROM alpine:latest

RUN apk add --no-cache redis \
    && mkdir -p /data \
    && chown -R redis:redis /data

USER redis
VOLUME /data
EXPOSE 6379

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD redis-cli ping | grep -q PONG || exit 1

CMD ["redis-server", "--appendonly", "yes", "--dir", "/data"]
