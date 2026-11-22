FROM python:3.12-slim AS base

WORKDIR /app

# Copy all source first (hatchling needs the package directory to build)
COPY pyproject.toml .
COPY app/ app/

# Install dependencies (hatchling builds the package from available sources)
RUN pip install --no-cache-dir .

COPY alembic/ alembic/
COPY alembic.ini .
COPY entrypoint.sh .
RUN chmod +x entrypoint.sh

EXPOSE 8000

ENTRYPOINT ["./entrypoint.sh"]
CMD ["gunicorn", "app.main:app", "-w", "4", "-k", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:8000", "--timeout", "120", "--graceful-timeout", "30"]
