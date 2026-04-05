# 🐳 JobAI Pro - Docker Quick Start

## 📋 Prerequisites

- Docker Desktop installed
- Docker Compose v2+ (included with Docker Desktop)
- 2GB+ RAM available

## 🚀 Run with Docker

### 1. Start PostgreSQL + Backend

```bash
# Copy environment file
cp .env.example .env

# Start services
docker-compose up -d postgres backend

# Check status
docker-compose ps

# View logs
docker-compose logs -f backend
docker-compose logs -f postgres
```

### 2. Access Services

| Service | URL | Description |
|---------|-----|-------------|
| **API Docs** | http://localhost:8000/docs | Swagger UI |
| **Health Check** | http://localhost:8000/health | Service status |
| **PostgreSQL** | localhost:5432 | Database (via DBeaver/pgAdmin) |

### 3. Run Full Stack (with Frontend)

```bash
docker-compose --profile full-stack up -d
```

Frontend: http://localhost:8502

## 🛑 Stop Services

```bash
# Stop all
docker-compose down

# Stop and remove volumes (⚠️ deletes all data)
docker-compose down -v
```

## 📊 Database Management

### Connect via psql

```bash
docker exec -it jobai-postgres psql -U jobai -d jobai_db
```

### View Tables

```sql
\dt
SELECT * FROM users;
SELECT * FROM task_logs;
SELECT * FROM job_scrapes;
```

### Backup Database

```bash
docker exec jobai-postgres pg_dump -U jobai jobai_db > backup_$(date +%Y%m%d).sql
```

### Restore Database

```bash
cat backup.sql | docker exec -i jobai-postgres psql -U jobai -d jobai_db
```

## 🐛 Troubleshooting

### Backend won't start

```bash
# Check logs
docker-compose logs backend

# Restart
docker-compose restart backend
```

### Database connection errors

```bash
# Check if postgres is healthy
docker-compose ps

# Wait for healthy status (may take 10-20s)
docker-compose logs -f postgres
```

### Reset everything

```bash
docker-compose down -v
docker-compose up -d
```

## 📦 Production Deployment

1. Update `.env` with secure passwords
2. Add SSL certificates
3. Use Docker Swarm or Kubernetes
4. Add monitoring (Prometheus + Grafana)
5. Set up log aggregation (ELK/Loki)

```bash
# Production build
docker-compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```
