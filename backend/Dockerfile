FROM python:3.13-slim
RUN pip install --no-cache-dir "uv>=0.9,<1"
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1
# Local development keeps the test tools; the production image is built with UV_SYNC_ARGS=--no-dev.
ARG UV_SYNC_ARGS=""
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project $UV_SYNC_ARGS
COPY . .
RUN groupadd --system --gid 10001 app && useradd --system --uid 10001 --gid app --home-dir /app app
EXPOSE 8000
# Production: gunicorn behind Caddy. compose.yaml (development) runs runserver instead and
# the worker and beat containers override the command.
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "60", "--access-logfile", "-"]
