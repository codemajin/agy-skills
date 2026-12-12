# Build from the official Python image (tiangolo/uvicorn-gunicorn-fastapi is deprecated; Item 48)
FROM python:3.14

WORKDIR /code

# Copy dependencies first to leverage Docker layer caching.
# Generate requirements.txt from uv.lock:
#   uv export --format requirements-txt --no-dev --no-emit-project --output-file requirements.txt
COPY ./requirements.txt /code/requirements.txt
RUN pip install --no-cache-dir --upgrade -r /code/requirements.txt

COPY ./app /code/app

# Run unprivileged services as a non-root user (Docker official best practice).
# Non-root users cannot bind ports < 1024, so use port 8000.
RUN useradd --create-home --uid 10001 app
USER app

# Use exec form (shell form prevents signals from reaching the app, breaking lifespan shutdown).
# pyproject.toml is not copied into the image, so pass the app path explicitly instead of relying on [tool.fastapi].
# On Kubernetes or other replica-managed platforms, omit --workers (1 process per container; Item 49).
# Behind a TLS-terminating proxy, add "--proxy-headers" and "--forwarded-allow-ips", "<proxy IP>" (Item 39).
# Behind a prefix-stripping proxy, add "--root-path", "/api" (Item 50).
# Never run migrations inside this CMD; run them in a separate pre-deploy job (Item 35).
CMD ["fastapi", "run", "app/main.py", "--port", "8000"]
