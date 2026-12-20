FROM python:3.13-alpine

LABEL org.opencontainers.image.title="Linux Node Doctor" \
      org.opencontainers.image.description="Pi Node health dashboard (SoloHost / Docker image)" \
      org.opencontainers.image.source="https://github.com/Nexus-PVE/node-doctor" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data PORT=8080

RUN addgroup -S app && adduser -S -G app -u 10001 app \
 && mkdir -p /data && chown app:app /data

WORKDIR /app
COPY nodedoctor ./nodedoctor

USER app
EXPOSE 8080
VOLUME ["/data"]
HEALTHCHECK --interval=60s --timeout=5s --start-period=20s \
  CMD wget -q -O - http://127.0.0.1:8080/healthz || exit 1
CMD ["python", "-m", "nodedoctor.launch"]
