FROM python:3.11-slim

WORKDIR /app
COPY backend/README.md /app/backend/README.md
COPY backend/pyproject.toml /app/backend/pyproject.toml
COPY backend/src /app/backend/src
RUN pip install --no-cache-dir /app/backend

ENV VERITY_API_HOST=0.0.0.0
EXPOSE 8080
CMD ["verity", "serve"]
