# Minimal Dockerfile - Only for PostgreSQL data initialization
# Backend runs locally with your own virtual environment
FROM postgres:16-alpine

COPY init-db.sql /docker-entrypoint-initdb.d/
