# 1. Web pages
FROM node:24-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

# 2. Application
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 WEATHERIQ_ROOT=/app HOST=0.0.0.0
WORKDIR /app
COPY pyproject.toml constraints.txt README.md LICENSE ./
COPY backend/ backend/
RUN pip install --no-cache-dir ".[assistant]" -c constraints.txt
COPY sql/ sql/
COPY data/ data/
COPY deliverables/ deliverables/
COPY --from=web /web/dist frontend/dist
RUN useradd --create-home weatheriq && chown -R weatheriq data deliverables
USER weatheriq
EXPOSE 8000
# The first start builds the synthetic data and fills the database. Later starts keep the database.
CMD ["python", "-m", "weatheriq", "ensure", "serve"]
