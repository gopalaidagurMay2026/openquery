# AI Query Router — Resources Required

> **Date:** July 2026
> **Version:** 1.0
> **Status:** Planning

---

## 1. Infrastructure Needs

### 1.1 V1: Home Server Deployment

| Resource | Specification | Cost |
|----------|---------------|------|
| **Server** | Home server (existing) | $0 |
| **Internet** | Static IP, 100Mbps+ | $50/month |
| **Electricity** | ~100W average | $15/month |
| **Domain** | .com domain | $12/year |
| **SSL Certificate** | Let's Encrypt | $0 |
| **TOTAL** | | **$65/month** |

### 1.2 V2: Cloud Deployment

| Resource | Specification | Cost |
|----------|---------------|------|
| **Frontend** | Vercel Pro | $20/month |
| **Backend** | Railway Pro | $20/month |
| **Database** | Supabase Pro | $25/month |
| **Cache** | Upstash Pro | $10/month |
| **CDN** | Cloudflare Free | $0 |
| **Monitoring** | Sentry Free + PostHog Free | $0 |
| **TOTAL** | | **$75/month** |

### 1.3 V3: Scaled Deployment

| Resource | Specification | Cost |
|----------|---------------|------|
| **Frontend** | Vercel Enterprise | $200/month |
| **Backend** | Railway Scale | $100/month |
| **Database** | Supabase Scale | $100/month |
| **Cache** | Upstash Scale | $50/month |
| **CDN** | Cloudflare Pro | $20/month |
| **Monitoring** | Sentry Team + PostHog Scale | $100/month |
| **Analytics** | PostHog Scale | $100/month |
| **TOTAL** | | **$670/month** |

---

## 2. Third-Party Services

### 2.1 Essential Services

| Service | Purpose | Cost | Free Tier |
|---------|---------|------|-----------|
| **Clerk** | Authentication | $0-25/month | 10K MAU free |
| **Stripe** | Payments | 2.9% + $0.30/transaction | No monthly fee |
| **Sentry** | Error tracking | $0-26/month | 5K errors/month free |
| **PostHog** | Analytics | $0-450/month | 1M events/month free |
| **Vercel** | Frontend hosting | $0-20/month | 100GB bandwidth free |
| **Railway** | Backend hosting | $0-20/month | $5 credit/month free |
| **Supabase** | Database | $0-25/month | 500MB database free |
| **Upstash** | Redis cache | $0-10/month | 10K commands/day free |

### 2.2 AI Provider APIs

| Provider | Cost | Notes |
|----------|------|-------|
| **OpenAI** | $0.005/1K tokens (GPT-4o) | Pay-per-use |
| **Anthropic** | $0.003/1K tokens (Claude 3.5) | Pay-per-use |
| **Google AI** | $0.007/1K tokens (Gemini 1.5) | Pay-per-use |
| **Open Source** | Hosting costs | Self-hosted |

---

## 3. Team Requirements

### 3.1 V1: Solo Founder

| Role | Responsibility | Time |
|------|----------------|------|
| **Founder/Developer** | Full-stack development, product, marketing | 60 hours/week |
| **AI Assistant** | Code generation, documentation, research | As needed |

### 3.2 V2: Small Team

| Role | Responsibility | Count | Cost |
|------|----------------|-------|------|
| **Founder/CEO** | Product, strategy, fundraising | 1 | $0 (equity) |
| **Full-Stack Developer** | Backend, frontend, DevOps | 1 | $80K/year |
| **Designer** | UI/UX, brand | 1 (part-time) | $40K/year |
| **Marketing** | Growth, content, community | 1 (part-time) | $40K/year |
| **TOTAL** | | 4 | **$160K/year** |

### 3.3 V3: Growth Team

| Role | Responsibility | Count | Cost |
|------|----------------|-------|------|
| **CEO** | Strategy, fundraising, partnerships | 1 | $120K/year |
| **CTO** | Architecture, technical leadership | 1 | $150K/year |
| **Backend Engineers** | API, infrastructure, scaling | 2 | $200K/year |
| **Frontend Engineers** | UI, UX, mobile | 2 | $200K/year |
| **DevOps** | Deployment, monitoring, security | 1 | $120K/year |
| **Product Manager** | Roadmap, requirements, user research | 1 | $110K/year |
| **Designer** | UI/UX, brand, marketing | 1 | $90K/year |
| **Marketing** | Growth, content, community | 1 | $80K/year |
| **Support** | Customer support, success | 1 | $60K/year |
| **TOTAL** | | 11 | **$1.13M/year** |

---

## 4. Budget Estimates

### 4.1 V1: MVP Launch (Months 1-3)

| Category | Monthly Cost | 3-Month Total |
|----------|--------------|---------------|
| Infrastructure | $65 | $195 |
| Third-party services | $50 | $150 |
| AI API costs | $100 | $300 |
| Domain & SSL | $1 | $3 |
| **TOTAL** | **$216** | **$648** |

### 4.2 V2: Growth Phase (Months 4-12)

| Category | Monthly Cost | 9-Month Total |
|----------|--------------|---------------|
| Infrastructure | $75 | $675 |
| Third-party services | $100 | $900 |
| AI API costs | $500 | $4,500 |
| Team (part-time) | $2,000 | $18,000 |
| Marketing | $500 | $4,500 |
| **TOTAL** | **$3,175** | **$28,575** |

### 4.3 V3: Scale Phase (Months 13-24)

| Category | Monthly Cost | 12-Month Total |
|----------|--------------|----------------|
| Infrastructure | $670 | $8,040 |
| Third-party services | $500 | $6,000 |
| AI API costs | $5,000 | $60,000 |
| Team (full-time) | $10,000 | $120,000 |
| Marketing | $2,000 | $24,000 |
| Office & legal | $1,000 | $12,000 |
| **TOTAL** | **$19,170** | **$230,040** |

---

## 5. Funding Requirements

### 5.1 Bootstrapping Path

| Phase | Capital Needed | Source |
|-------|----------------|--------|
| MVP (Months 1-3) | $648 | Personal savings |
| Growth (Months 4-12) | $28,575 | Revenue + savings |
| Scale (Months 13-24) | $230,040 | Revenue + small round |

**Total bootstrapping requirement: ~$260K over 24 months**

### 5.2 VC Path

| Round | Amount | Use | Milestone |
|-------|--------|-----|-----------|
| Pre-seed | $250K | MVP, team | 1K MAU |
| Seed | $1M | Team, marketing | 10K MAU, $10K MRR |
| Series A | $5M | Scale, enterprise | 100K MAU, $100K MRR |

---

## 6. Timeline & Milestones

### 6.1 V1: MVP (Months 1-3)

| Month | Milestone | Deliverable |
|-------|-----------|-------------|
| 1 | Foundation | Auth, database, basic API |
| 2 | Core features | Query routing, provider integration |
| 3 | Launch | Beta launch, 100 users |

### 6.2 V2: Growth (Months 4-12)

| Month | Milestone | Deliverable |
|-------|-----------|-------------|
| 4-6 | Intelligence | Self-learning, advanced matching |
| 7-9 | Enterprise | SSO, audit, team features |
| 10-12 | Scale | 10K MAU, $10K MRR |

### 6.3 V3: Scale (Months 13-24)

| Month | Milestone | Deliverable |
|-------|-----------|-------------|
| 13-15 | Marketplace | Third-party providers |
| 16-18 | Global | Multi-region, international |
| 19-24 | Platform | 100K MAU, $100K MRR |

---

*Document version 1.0 — July 2026*
