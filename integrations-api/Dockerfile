FROM python:3.12-slim

ARG APP_UID=1001
ARG APP_GID=1001

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

RUN if ! getent group "${APP_GID}" >/dev/null; then groupadd --gid "${APP_GID}" appuser; fi \
    && GROUP_NAME="$(getent group "${APP_GID}" | cut -d: -f1)" \
    && if ! id -u "${APP_UID}" >/dev/null 2>&1; then useradd --uid "${APP_UID}" --gid "${GROUP_NAME}" --home-dir /app --shell /usr/sbin/nologin appuser; fi

COPY app/ ./app/

RUN mkdir -p /data \
    && chown -R "${APP_UID}:${APP_GID}" /app /data

ENV PYTHONUNBUFFERED=1 \
    TZ=America/Sao_Paulo

EXPOSE 5017

USER ${APP_UID}:${APP_GID}

ENTRYPOINT ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "5017"]
