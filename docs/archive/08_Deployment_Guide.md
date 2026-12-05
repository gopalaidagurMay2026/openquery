# AI Query Router — Deployment Guide

> **Date:** July 2026
> **Version:** 1.0
> **Status:** Planning

---

## 1. Infrastructure Setup

### 1.1 V1: Home Server Deployment

```bash
# System requirements
- OS: Ubuntu 22.04 LTS or similar
- RAM: 8GB minimum, 16GB recommended
- Storage: 100GB SSD
- CPU: 4 cores minimum
- Network: Static IP, port forwarding (80, 443)

# Install dependencies
sudo apt update && sudo apt upgrade -y
sudo apt install -y docker.io docker-compose nginx certbot python3.11 python3.11-venv

# Clone repository
git clone https://github.com/your-org/ai-query-router.git
cd ai-query-router

# Setup environment
cp .env.example .env
# Edit .env with your API keys and configuration

# Start services
docker-compose up -d

# Setup SSL certificate
sudo certbot --nginx -d your-domain.com

# Configure Nginx
sudo cp nginx/nginx.conf /etc/nginx/nginx.conf
sudo nginx -t && sudo systemctl reload nginx
```

### 1.2 Docker Compose Configuration

```yaml
version: '3.8'

services:
  # Backend API
  api:
    build: ./backend
    ports:
      - "8000:8000"
    environment:
      - DATABASE_URL=${DATABASE_URL}
      - REDIS_URL=${REDIS_URL}
      - OPENAI_API_KEY=${OPENAI_API_KEY}
      - ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY}
      - GOOGLE_AI_API_KEY=${GOOGLE_AI_API_KEY}
      - STRIPE_SECRET_KEY=${STRIPE_SECRET_KEY}
      - CLERK_SECRET_KEY=${CLERK_SECRET_KEY}
    depends_on:
      - redis
      - postgres
    restart: unless-stopped

  # Background worker
  worker:
    build: ./backend
    command: celery -A app.celery worker --loglevel=info
    environment:
      - DATABASE_URL=${DATABASE_URL}
      - REDIS_URL=${REDIS_URL}
    depends_on:
      - redis
      - postgres
    restart: unless-stopped

  # Redis cache
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    restart: unless-stopped

  # PostgreSQL database
  postgres:
    image: postgres:15-alpine
    environment:
      - POSTGRES_DB=${POSTGRES_DB:-aiqueryrouter}
      - POSTGRES_USER=${POSTGRES_USER:-postgres}
      - POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"
    restart: unless-stopped

  # Nginx reverse proxy
  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf
      - ./nginx/ssl:/etc/nginx/ssl
    depends_on:
      - api
    restart: unless-stopped

volumes:
  redis_data:
  postgres_data:
```

### 1.3 V2: Cloud Deployment (Vercel + Railway)

```yaml
# vercel.json
{
  "version": 2,
  "builds": [
    {
      "src": "frontend/**",
      "use": "@vercel/next"
    }
  ],
  "routes": [
    {
      "src": "/api/(.*)",
      "destination": "https://api.your-domain.com/$1"
    }
  ]
}

# railway.json
{
  "build": {
    "builder": "DOCKERFILE",
    "dockerfilePath": "Dockerfile"
  },
  "deploy": {
    "startCommand": "uvicorn app.main:app --host 0.0.0.0 --port $PORT",
    "healthcheckPath": "/health",
    "healthcheckTimeout": 10,
    "restartPolicyType": "ON_FAILURE",
    "restartPolicyMaxRetries": 3
  }
}
```

### 1.4 Environment Variables

```bash
# Database
DATABASE_URL=postgresql://postgres:password@localhost:5432/aiqueryrouter
REDIS_URL=redis://localhost:6379

# Authentication
CLERK_SECRET_KEY=sk_live_xxxxx
CLERK_PUBLISHABLE_KEY=pk_live_xxxxx

# AI Providers
OPENAI_API_KEY=sk-xxxxx
ANTHROPIC_API_KEY=sk-ant-xxxxx
GOOGLE_AI_API_KEY=xxxxx

# Payments
STRIPE_SECRET_KEY=sk_live_xxxxx
STRIPE_WEBHOOK_SECRET=whsec_xxxxx

# Application
APP_URL=https://your-domain.com
API_URL=https://api.your-domain.com
FRONTEND_URL=https://your-domain.com

# Monitoring
SENTRY_DSN=https://xxxxx@sentry.io/xxxxx
POSTHOG_API_KEY=phc_xxxxx

# Security
JWT_SECRET=your-super-secret-jwt-key
ENCRYPTION_KEY=your-encryption-key
```

---

## 2. CI/CD Pipeline

### 2.1 GitHub Actions Workflow

```yaml
# .github/workflows/ci.yml
name: CI/CD Pipeline

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    
    steps:
      - uses: actions/checkout@v3
      
      - name: Setup Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.11'
      
      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt
          pip install -r requirements-dev.txt
      
      - name: Run linting
        run: |
          flake8 app/
          mypy app/
          black --check app/
      
      - name: Run tests
        run: |
          pytest tests/ -v --cov=app --cov-report=xml
      
      - name: Upload coverage
        uses: codecov/codecov-action@v3
        with:
          file: ./coverage.xml

  deploy:
    needs: test
    runs-on: ubuntu-latest
    if: github.ref == 'refs/heads/main'
    
    steps:
      - uses: actions/checkout@v3
      
      - name: Deploy to Railway
        uses: bervProject/railway-deploy@main
        with:
          railway_token: ${{ secrets.RAILWAY_TOKEN }}
          service: api
      
      - name: Deploy frontend to Vercel
        uses: amondnet/vercel-action@v25
        with:
          vercel-token: ${{ secrets.VERCEL_TOKEN }}
          vercel-org-id: ${{ secrets.VERCEL_ORG_ID }}
          vercel-project-id: ${{ secrets.VERCEL_PROJECT_ID }}
```

---

## 3. Monitoring & Alerting

### 3.1 Sentry Configuration

```python
# app/monitoring/sentry.py
import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration

def init_sentry():
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        integrations=[
            FastApiIntegration(),
            SqlalchemyIntegration()
        ],
        traces_sample_rate=0.1,
        profiles_sample_rate=0.1,
        environment=settings.ENVIRONMENT,
        release=settings.VERSION
    )
```

### 3.2 PostHog Analytics

```python
# app/analytics/posthog.py
import posthog

def init_posthog():
    posthog.api_key = settings.POSTHOG_API_KEY
    posthog.host = 'https://app.posthog.com'

def track_event(user_id: str, event: str, properties: dict):
    posthog.capture(
        user_id=user_id,
        event=event,
        properties=properties
    )
```

### 3.3 Health Check Endpoint

```python
# app/api/health.py
from fastapi import APIRouter, Depends
from app.database import get_db
from app.cache import get_redis

router = APIRouter()

@router.get("/health")
async def health_check(
    db=Depends(get_db),
    redis=Depends(get_redis)
):
    """Health check endpoint."""
    
    checks = {
        "database": await check_database(db),
        "redis": await check_redis(redis),
        "providers": await check_providers()
    }
    
    all_healthy = all(checks.values())
    
    return {
        "status": "healthy" if all_healthy else "degraded",
        "checks": checks,
        "timestamp": datetime.utcnow().isoformat()
    }

async def check_database(db) -> bool:
    try:
        await db.execute("SELECT 1")
        return True
    except Exception:
        return False

async def check_redis(redis) -> bool:
    try:
        await redis.ping()
        return True
    except Exception:
        return False

async def check_providers() -> bool:
    # Check if at least one provider is available
    try:
        # Quick test with minimal query
        return True
    except Exception:
        return False
```

---

## 4. Scaling Procedures

### 4.1 Horizontal Scaling

```yaml
# kubernetes/horizontal-pod-autoscaler.yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: api-autoscaler
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: api-deployment
  minReplicas: 2
  maxReplicas: 10
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 70
    - type: Resource
      resource:
        name: memory
        target:
          type: Utilization
          averageUtilization: 80
```

### 4.2 Database Scaling

```sql
-- Read replica setup
CREATE SUBSCRIPTION provider_performance_subscription
    CONNECTION 'host=replica-host port=5432 dbname=aiqueryrouter user=replicator'
    PUBLICATION provider_performance_publication;

-- Connection pooling (PgBouncer)
[databases]
aiqueryrouter = host=localhost port=5432 dbname=aiqueryrouter

[pgbouncer]
pool_mode = transaction
max_client_conn = 100
default_pool_size = 20
```

---

## 5. Backup & Recovery

### 5.1 Database Backup

```bash
#!/bin/bash
# scripts/backup.sh

BACKUP_DIR="/backups/postgres"
DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="$BACKUP_DIR/backup_$DATE.sql.gz"

# Create backup
pg_dump -h localhost -U postgres aiqueryrouter | gzip > $BACKUP_FILE

# Upload to S3
aws s3 cp $BACKUP_FILE s3://your-backup-bucket/postgres/

# Clean old backups (keep 30 days)
find $BACKUP_DIR -name "backup_*.sql.gz" -mtime +30 -delete
```

### 5.2 Recovery Procedure

```bash
#!/bin/bash
# scripts/restore.sh

BACKUP_FILE=$1

# Download from S3
aws s3 cp s3://your-backup-bucket/postgres/$BACKUP_FILE /tmp/

# Restore database
gunzip -c /tmp/$BACKUP_FILE | psql -h localhost -U postgres aiqueryrouter

# Verify restoration
psql -h localhost -U postgres aiqueryrouter -c "SELECT COUNT(*) FROM users;"
```

---

*Document version 1.0 — July 2026*
