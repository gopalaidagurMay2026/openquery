# AI Query Router — Architecture Specification

> **Date:** July 2026
> **Version:** 2.0
> **Status:** Active Development

---

## 0. Open-Source AI Quality Stack

### 0.1 Core Library Integration

| Category | Library | GitHub | Purpose |
|----------|---------|--------|---------|
| **Prompt Optimization** | DSPy | stanfordnlp/dspy | Auto-compile prompts per domain |
| | PromptWizard | microsoft/PromptWizard | Task-aware self-evolving prompts |
| | Instructor | jxnl/instructor | Type-safe provider output |
| | Outlines | dottxt-ai/outlines | Guaranteed JSON structure |
| **Quality Evaluation** | Ragas | explodinggradients/ragas | Hallucination + faithfulness scoring |
| | Vera | google/vera | Hybrid eval (rule + LLM) |
| | ASSERT | responsibleai/ASSERT | Spec-driven requirement testing |
| **Observability** | Langfuse | langfuse/langfuse | Cost, latency, quality tracking |
| | OpenLIT | openlit/openlit | OpenTelemetry-native + 11 eval types |
| **Document Processing** | Marker | VikParuchuri/marker | PDF → Markdown conversion |
| | Chonkie | bhavnicksm/chonkie | Smart context-aware chunking |
| | LangExtract | google/langextract | Structured extraction from unstructured text |
| **Vector Search** | Qdrant | qdrant/qdrant | High-performance vector DB |
| | Weaviate | Weaviate/weaviate | Hybrid vector + keyword search |
| | VelociRAG | HaseebKhalid1507/velocirag | 4-layer RAG fusion |
| **Security** | Agent Governance Toolkit | microsoft/agent-governance-toolkit | OWASP policy enforcement |
| | Adrian | secureagentics/Adrian | Runtime agent protection |
| | NeMo Guardrails | NVIDIA/NeMo-Guardrails | Input/output guardrails |
| | Garak | NVIDIA/garak | Vulnerability scanning |
| **Code Generation** | OpenCode | sst/opencode | AI-native coding agent |
| **LLM Orchestration** | LiteLLM | BerriAI/litellm | 100+ provider proxy |
| | Ollama | ollama/ollama | Local model hosting |

### 0.2 Open-Source Stack Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         OPEN-SOURCE AI STACK                                 │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                               │
│  LAYER 1: OPTIMIZATION                                                        │
│  ├── DSPy: Auto-compile prompts for coding/writing/analysis domains          │
│  ├── PromptWizard: Task-aware self-evolving prompts                           │
│  ├── Instructor: Type-safe provider output with retries                      │
│  └── Outlines: Guaranteed JSON structure via grammar-guided decoding         │
│                                                                               │
│  LAYER 2: QUALITY                                                             │
│  ├── Ragas: Hallucination detection + faithfulness scoring                   │
│  ├── Vera: Hybrid evaluation (rule-based + LLM judge)                        │
│  ├── ASSERT: Requirement-driven test case generation                         │
│  └── Langfuse: Full observability (cost, latency, quality)                   │
│                                                                               │
│  LAYER 3: PROCESSING                                                          │
│  ├── Marker: PDF → Markdown with structure preservation                      │
│  ├── Chonkie: Smart chunking with semantic boundaries                        │
│  ├── LangExtract: Structured output from unstructured text                   │
│  └── Qdrant/Weaviate: Vector search + hybrid retrieval                       │
│                                                                               │
│  LAYER 4: ORCHESTRATION                                                       │
│  ├── LiteLLM: Multi-provider proxy (100+ LLM APIs)                           │
│  ├── Ollama: Local model hosting for privacy-sensitive queries               │
│  └── vLLM: High-throughput inference engine                                   │
│                                                                               │
│  LAYER 5: SECURITY                                                            │
│  ├── Agent Governance Toolkit: Policy enforcement framework                  │
│  ├── NeMo Guardrails: Input/output content filtering                         │
│  ├── Adrian: Runtime protection against prompt injection                     │
│  └── Garak: Vulnerability scanning for LLM applications                      │
│                                                                               │
│  LAYER 6: LEARNING                                                            │
│  ├── Self-Learning Agent: Continuous tool discovery + integration            │
│  ├── Quality Feedback Loop: User ratings → routing adjustments               │
│  └── Prompt Evolution: DSPy compiles → tests → improves prompts              │
│                                                                               │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 1. High-Level System Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              CLIENTS                                         │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │   Web App    │  │  Mobile App │  │  API Client │  │   Voice     │        │
│  │  (Next.js)   │  │  (React     │  │  (SDK)      │  │   Interface │        │
│  │              │  │   Native)   │  │             │  │             │        │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘        │
│                                                                               │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                            API GATEWAY                                        │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                               │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │                     Cloudflare Edge                                 │    │
│  │  • DDoS protection                                                  │    │
│  │  • Rate limiting (1000 req/min per user)                            │    │
│  │  • SSL termination                                                  │    │
│  │  • Geographic routing                                               │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                               │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │                     Vercel Edge Functions                           │    │
│  │  • Authentication (Clerk)                                           │    │
│  │  • Request validation                                               │    │
│  │  • API key management                                               │    │
│  │  • Request logging                                                  │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                               │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         APPLICATION LAYER                                    │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                               │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │                     FastAPI Backend                                  │    │
│  │                                                                      │    │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐                │    │
│  │  │   Query      │  │   Routing   │  │   Provider  │                │    │
│  │  │   Analyzer   │  │   Engine    │  │   Adapter   │                │    │
│  │  │              │  │             │  │             │                │    │
│  │  │ • Intent     │  │ • Free tier │  │ • NVIDIA NIM│                │    │
│  │  │ • Complexity │  │ • Quality   │  │ • Groq      │                │    │
│  │  │ • Language   │  │ • Load bal  │  │ • Together  │                │    │
│  │  │ • Domain     │  │ • Fallback  │  │ • Hugging   │                │    │
│  │  └─────────────┘  └─────────────┘  └─────────────┘                │    │
│  │                                                                      │    │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐                │    │
│  │  │   User      │  │   Billing   │  │   Analytics │                │    │
│  │  │   Management│  │   Engine    │  │   Engine    │                │    │
│  │  │              │  │             │  │             │                │    │
│  │  │ • Auth       │  │ • Stripe    │  │ • Usage     │                │    │
│  │  │ • Profiles   │  │ • Invoicing │  │ • Quality   │                │    │
│  │  │ • Prefs      │  │ • Budgets   │  │ • Cost      │                │    │
│  │  │ • History    │  │ • Alerts    │  │ • Revenue   │                │    │
│  │  └─────────────┘  └─────────────┘  └─────────────┘                │    │
│  │                                                                      │    │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐                │    │
│  │  │   Synthesis  │  │   Prompt    │  │   Quality   │                │    │
│  │  │   Engine     │  │   Optimizer │  │   Engine    │                │    │
│  │  │              │  │             │  │             │                │    │
│  │  │ • Compare    │  │ • DSPy      │  │ • Ragas     │                │    │
│  │  │ • Rank       │  │ • Domain    │  │ • Vera      │                │    │
│  │  │ • Merge      │  │ • Optimize  │  │ • ASSERT    │                │    │
│  │  │ • Dedup      │  │ • Validate  │  │ • Langfuse  │                │    │
│  │  └─────────────┘  └─────────────┘  └─────────────┘                │    │
│  │                                                                      │    │
│  │  ┌─────────────────────────────────────────────────────────────┐    │    │
│  │  │              SELF-LEARNING AGENT                             │    │    │
│  │  │                                                              │    │    │
│  │  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │    │    │
│  │  │  │  Discovery   │  │  Evaluation  │  │  Integration│        │    │    │
│  │  │  │              │  │              │  │              │        │    │    │
│  │  │  │ • GitHub API │  │ • Auto-test  │  │ • API wrap   │        │    │    │
│  │  │  │ • arXiv      │  │ • Score      │  │ • Provider   │        │    │    │
│  │  │  │ • Hugging    │  │ • Benchmark  │  │   registry   │        │    │    │
│  │  │  │   Face       │  │ • License    │  │ • A/B test   │        │    │    │
│  │  │  │ • PyPI       │  │   check      │  │ • Rollout    │        │    │    │
│  │  │  └─────────────┘  └─────────────┘  └─────────────┘        │    │    │
│  │  │                                                              │    │    │
│  │  └─────────────────────────────────────────────────────────────┘    │    │
│  │                                                                      │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                               │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           DATA LAYER                                         │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │ PostgreSQL   │  │    Redis    │  │  Qdrant     │  │    S3       │        │
│  │ (Supabase)   │  │ (Upstash)   │  │ (Vector DB) │  │ (Vercel)    │        │
│  │              │  │             │  │             │  │             │        │
│  │ • Users      │  │ • Sessions  │  │ • Query     │  │ • Uploads   │        │
│  │ • Queries    │  │ • Cache     │  │   embeddings│  │ • Exports   │        │
│  │ • Billing    │  │ • Rate lim  │  │ • Provider  │  │ • Backups   │        │
│  │ • Analytics  │  │ • Queue     │  │   quality   │  │             │        │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘        │
│                                                                               │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │                     QUALITY DATA STORES                             │    │
│  │                                                                      │    │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐                │    │
│  │  │ Test Cases   │  │ Quality     │  │ Tool        │                │    │
│  │  │ Database     │  │ Scores      │  │ Registry    │                │    │
│  │  │              │  │             │  │             │                │    │
│  │  │ • Assertions │  │ • Ragas     │  │ • GitHub    │                │    │
│  │  │ • Expected   │  │   scores    │  │   repos     │                │    │
│  │  │   outputs    │  │ • Vera      │  │ • Quality   │                │    │
│  │  │ • Domains    │  │   ratings   │  │   metrics   │                │    │
│  │  │ • Difficulty │  │ • User      │  │ • License   │                │    │
│  │  │              │  │   feedback  │  │   info      │                │    │
│  │  └─────────────┘  └─────────────┘  └─────────────┘                │    │
│  │                                                                      │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                                                               │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                       EXTERNAL SERVICES                                      │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │ NVIDIA NIM  │  │    Groq     │  │  Together   │  │ Hugging     │        │
│  │ (1000/mo)   │  │ (30 req/min)│  │  ($5 free)  │  │ Face        │        │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘        │
│                                                                               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │   OpenAI    │  │  Anthropic  │  │   Google    │  │   Stripe    │        │
│  │ (free credit│  │  (free tier)│  │   AI free   │  │   API       │        │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘        │
│                                                                               │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │   Clerk     │  │   Sentry    │  │   PostHog   │  │   Vercel    │        │
│  │   Auth      │  │   Errors    │  │   Analytics │  │   Hosting   │        │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘        │
│                                                                               │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Service Boundaries

### Service 1: Query Analyzer

**Responsibility:** Analyze incoming queries to determine intent, complexity, and requirements.

**Inputs:**
- User query (text, image, document)
- User context (preferences, history, budget)

**Outputs:**
- Query classification (intent, complexity, language)
- Privacy sensitivity score
- Latency requirements
- Recommended provider category

**Dependencies:**
- NLP model for classification
- User profile service
- Rate limiter

---

### Service 2: Routing Engine

**Responsibility:** Select the optimal provider for each query based on multiple criteria.

**Inputs:**
- Query classification from Analyzer
- Available providers and their capabilities
- User preferences and budget
- Real-time provider status

**Outputs:**
- Selected provider
- Routing rationale
- Cost estimate
- Quality estimate

**Dependencies:**
- Provider registry
- Cost optimizer
- Quality scorer
- Load balancer

---

### Service 3: Provider Adapter

**Responsibility:** Translate queries to provider-specific formats and handle API communication.

**Inputs:**
- Selected provider
- Query in normalized format
- Provider-specific parameters

**Outputs:**
- Provider response
- Usage statistics (tokens, latency)
- Error information

**Dependencies:**
- Provider APIs (OpenAI, Anthropic, Google)
- Circuit breaker
- Retry logic
- Rate limiter

---

### Service 4: User Management

**Responsibility:** Handle authentication, authorization, and user profiles.

**Inputs:**
- Authentication requests
- Profile updates
- Preference changes

**Outputs:**
- Auth tokens
- User profiles
- Preference settings
- Usage history

**Dependencies:**
- Clerk auth service
- User database
- Session store

---

### Service 5: Billing Engine

**Responsibility:** Handle subscriptions, usage tracking, and payments.

**Inputs:**
- Subscription changes
- Usage events
- Payment information

**Outputs:**
- Subscription status
- Invoices
- Payment confirmations
- Budget alerts

**Dependencies:**
- Stripe API
- Usage database
- Invoice generator
- Email service

---

### Service 6: Analytics Engine

**Responsibility:** Track usage, quality, and business metrics.

**Inputs:**
- Query events
- User interactions
- Provider performance
- Billing data

**Outputs:**
- Usage dashboards
- Quality reports
- Cost analysis
- Business metrics

**Dependencies:**
- Event store
- PostHog analytics
- Reporting engine

---

### Service 7: Synthesis Engine

**Responsibility:** Compare multiple provider responses, rank by quality, and synthesize the best answer.

**Inputs:**
- Multiple provider responses (3-5 free-tier models)
- Query classification from Analyzer
- Quality scores from Quality Engine

**Outputs:**
- Ranked responses with quality scores
- Synthesized best response
- Deduplicated content
- Confidence metrics

**Dependencies:**
- Quality Engine (Ragas + Vera scoring)
- Provider responses from parallel routing
- DSPy-optimized comparison prompts

---

### Service 8: Prompt Optimizer

**Responsibility:** Auto-optimize user prompts before routing to providers using DSPy and domain-specific training.

**Inputs:**
- Raw user query
- Domain classification (coding, writing, analysis, math, creative)
- Historical optimization data

**Outputs:**
- Optimized prompt for each domain
- Provider-specific prompt adaptations
- Quality predictions

**Dependencies:**
- DSPy for prompt compilation
- Instructor for type-safe validation
- Outlines for guaranteed JSON output
- Training data from quality feedback loop

---

### Service 9: Quality Engine

**Responsibility:** Evaluate response quality using hybrid approach (rule-based + LLM judge + user feedback).

**Inputs:**
- Provider responses
- Query context
- User feedback

**Outputs:**
- Hallucination scores (Ragas)
- Faithfulness metrics
- Relevance scores
- Quality rankings

**Dependencies:**
- Ragas for hallucination detection
- Vera for hybrid evaluation
- ASSERT for spec-driven testing
- Langfuse for observability

---

### Service 10: Self-Learning Agent

**Responsibility:** Continuously discover, evaluate, and integrate new open-source tools and libraries.

**Inputs:**
- GitHub trending repositories
- Papers with Code new releases
- Hugging Face model updates
- PyPI/npm package releases
- arXiv papers with code

**Outputs:**
- New tool recommendations
- Integration readiness scores
- Quality benchmarks
- A/B test results

**Dependencies:**
- GitHub API for repository discovery
- Papers with Code API
- Hugging Face API
- PyPI/npm APIs
- Automated testing framework

---

## 3. Data Flow Diagrams

### 3.1 Query Processing Flow

```
USER                    API GATEWAY              QUERY ANALYZER
  │                           │                          │
  │  1. Submit query          │                          │
  │──────────────────────────>│                          │
  │                           │  2. Validate & authenticate
  │                           │─────────────────────────>│
  │                           │                          │
  │                           │  3. Classify query       │
  │                           │                          │
  │                           │  4. Return classification
  │                           │<─────────────────────────│
  │                           │                          │
  │                           │                          │
API GATEWAY              ROUTING ENGINE           PROVIDER ADAPTER
  │                           │                          │
  │  5. Route query           │                          │
  │──────────────────────────>│                          │
  │                           │  6. Select provider      │
  │                           │─────────────────────────>│
  │                           │                          │
  │                           │  7. Forward to provider  │
  │                           │                          │
  │                           │  8. Return response      │
  │                           │<─────────────────────────│
  │                           │                          │
  │  9. Return to user        │                          │
  │<──────────────────────────│                          │
  │                           │                          │
  │                           │                          │
USER                    BILLING ENGINE           ANALYTICS ENGINE
  │                           │                          │
  │  10. Record usage         │                          │
  │                           │─────────────────────────>│
  │                           │                          │
  │  11. Update balance       │                          │
  │                           │<─────────────────────────│
  │                           │                          │
  │  12. Send receipt         │                          │
  │<──────────────────────────│                          │
```

### 3.2 Synthesis Flow (Free-Tier Multi-Provider)

```
USER                QUERY ANALYZER          PROMPT OPTIMIZER
  │                        │                        │
  │ 1. Submit query        │                        │
  │───────────────────────>│                        │
  │                        │ 2. Classify domain     │
  │                        │───────────────────────>│
  │                        │                        │ 3. Optimize prompt
  │                        │                        │    (DSPy compile)
  │                        │ 4. Return optimized    │
  │                        │<───────────────────────│
  │                        │                        │
QUERY ANALYZER        ROUTING ENGINE        PROVIDER ADAPTERS
  │                        │                        │
  │ 5. Route to 3-5       │                        │
  │    free providers      │───────────────────────>│
  │                        │                        │
  │                        │  6. Parallel calls:    │
  │                        │  • NVIDIA NIM          │
  │                        │  • Groq                │
  │                        │  • Together AI         │
  │                        │  • Hugging Face        │
  │                        │                        │
  │                        │  7. Return responses   │
  │                        │<───────────────────────│
  │                        │                        │
PROVIDER ADAPTERS      SYNTHESIS ENGINE      QUALITY ENGINE
  │                        │                        │
  │ 8. Collect all         │                        │
  │    responses           │───────────────────────>│
  │                        │                        │ 9. Score each:
  │                        │                        │    • Hallucination
  │                        │                        │    • Faithfulness
  │                        │                        │    • Relevance
  │                        │ 10. Return scores     │
  │                        │<───────────────────────│
  │                        │                        │
  │ 11. Rank & merge       │                        │
  │     best response      │                        │
  │                        │                        │
USER                SYNTHESIS ENGINE        ANALYTICS ENGINE
  │                        │                        │
  │ 12. Return best        │                        │
  │     synthesized answer │                        │
  │<───────────────────────│                        │
  │                        │ 13. Log quality metrics│
  │                        │───────────────────────>│
  │                        │                        │ 14. Update routing
  │                        │                        │     weights
```

### 3.3 Self-Learning Discovery Flow

```
SELF-LEARNING AGENT       EXTERNAL APIS        EVALUATION ENGINE
  │                            │                      │
  │ 1. Discover new tools:     │                      │
  │    • GitHub trending       │                      │
  │    • Papers with Code      │                      │
  │    • Hugging Face          │                      │
  │    • PyPI/npm              │                      │
  │───────────────────────────>│                      │
  │                            │                      │
  │ 2. Fetch repository info   │                      │
  │<───────────────────────────│                      │
  │                            │                      │
  │ 3. Auto-test integration   │                      │
  │──────────────────────────────────────────────────>│
  │                            │                      │
  │ 4. Run quality benchmarks  │                      │
  │                            │                      │
  │ 5. Check license compat    │                      │
  │                            │                      │
  │ 6. Return readiness score  │                      │
  │<──────────────────────────────────────────────────│
  │                            │                      │
EVALUATION ENGINE        INTEGRATION LAYER     PROVIDER REGISTRY
  │                            │                      │
  │ 7. Create API wrapper      │                      │
  │───────────────────────────>│                      │
  │                            │ 8. Add to registry   │
  │                            │─────────────────────>│
  │                            │                      │
  │ 9. A/B test with existing  │                      │
  │                            │                      │
  │ 10. Gradual rollout if     │                      │
  │     quality improves       │                      │
```

### 3.4 Subscription Upgrade Flow

```
USER                    STRIPE                  BILLING ENGINE
  │                         │                          │
  │  1. Click "Upgrade"     │                          │
  │────────────────────────>│                          │
  │                         │                          │
  │  2. Checkout session    │                          │
  │<────────────────────────│                          │
  │                         │                          │
  │  3. Complete payment    │                          │
  │────────────────────────>│                          │
  │                         │                          │
  │                         │  4. Webhook: payment success
  │                         │─────────────────────────>│
  │                         │                          │
  │                         │  5. Activate subscription
  │                         │                          │
  │                         │  6. Update usage limits  │
  │                         │                          │
  │  7. Confirmation email  │                          │
  │<────────────────────────│                          │
```

### 3.3 Self-Learning Flow (V2)

```
ANALYTICS ENGINE          QUALITY SCORER         ROUTING ENGINE
  │                           │                          │
  │  1. Collect feedback      │                          │
  │─────────────────────────>│                          │
  │                           │                          │
  │  2. Update quality scores │                          │
  │                           │─────────────────────────>│
  │                           │                          │
  │  3. Adjust routing weights│                          │
  │                           │                          │
  │  4. A/B test new routing  │                          │
  │                           │                          │
  │  5. Measure improvement  │                          │
  │                           │                          │
  │  6. Deploy if successful │                          │
  │                           │                          │
```

---

## 4. Technology Choices

### 4.1 Frontend

| Technology | Choice | Rationale |
|------------|--------|-----------|
| Framework | Next.js 14 | React ecosystem, SSR, great DX |
| Styling | Tailwind CSS | Rapid development, consistent design |
| State Management | Zustand | Simple, lightweight, TypeScript-first |
| UI Components | shadcn/ui | Accessible, customizable, no vendor lock |
| Forms | React Hook Form | Performance, validation, TypeScript support |

### 4.2 Backend

| Technology | Choice | Rationale |
|------------|--------|-----------|
| Framework | FastAPI | Python ecosystem, async support, auto-docs |
| Language | Python 3.11+ | AI/ML ecosystem, rapid development |
| Task Queue | BullMQ (Redis) | Reliable job processing, prioritization |
| Caching | Redis (Upstash) | In-memory performance, serverless-friendly |
| WebSockets | FastAPI WebSockets | Real-time updates, streaming |

### 4.3 Database

| Technology | Choice | Rationale |
|------------|--------|-----------|
| Primary DB | PostgreSQL (Supabase) | Reliability, SQL, Row-Level Security |
| Cache | Redis (Upshift) | Performance, TTL support |
| Vector DB | Pinecone | Semantic search, managed service |
| File Storage | Vercel Blob | Simple, integrated |

### 4.4 External Services

| Technology | Choice | Rationale |
|------------|--------|-----------|
| Auth | Clerk | Easy integration, social logins |
| Payments | Stripe | Industry standard, Stripe Connect |
| Analytics | PostHog | Privacy-focused, product analytics |
| Error Tracking | Sentry | Real-time errors, performance monitoring |
| Hosting | Vercel | Frontend, edge functions, great DX |
| Backend Hosting | Railway | Simple, scalable, Python support |

### 4.5 AI/ML — Open-Source Stack

| Category | Technology | Rationale |
|----------|------------|-----------|
| **Prompt Optimization** | DSPy | Auto-compile prompts per domain, learn from feedback |
| | PromptWizard | Task-aware self-evolving prompt refinement |
| | Instructor | Type-safe provider output with retries |
| | Outlines | Guaranteed JSON structure via grammar-guided decoding |
| **Quality Evaluation** | Ragas | Hallucination detection + faithfulness scoring |
| | Vera | Hybrid eval (rule-based + LLM judge) |
| | ASSERT | Requirement-driven test case generation |
| **Observability** | Langfuse | Cost, latency, quality tracking |
| | OpenLIT | OpenTelemetry-native + 11 evaluation types |
| **Document Processing** | Marker | PDF → Markdown with structure preservation |
| | Chonkie | Smart context-aware chunking |
| | LangExtract | Structured extraction from unstructured text |
| **Vector Search** | Qdrant | High-performance vector DB (self-hosted) |
| | Weaviate | Hybrid vector + keyword search |
| | VelociRAG | 4-layer RAG fusion for fast retrieval |
| **LLM Orchestration** | LiteLLM | Multi-provider proxy (100+ LLM APIs) |
| | Ollama | Local model hosting for privacy-sensitive queries |
| | vLLM | High-throughput inference engine |
| **Security** | Agent Governance Toolkit | OWASP policy enforcement framework |
| | NeMo Guardrails | Input/output content filtering |
| | Adrian | Runtime protection against prompt injection |
| | Garak | Vulnerability scanning for LLM applications |

### 4.6 Free-Tier Provider Routing

| Provider | Free Tier | Rate Limit | Best For |
|----------|-----------|------------|----------|
| NVIDIA NIM | 1000 credits/month | 5 req/min | Complex reasoning, code |
| Groq | Unlimited | 30 req/min | Fast inference, chat |
| Together AI | $5 free credit | 20 req/min | Balanced quality |
| Hugging Face | Free inference | Variable | Open-source models |
| Mistral | Free tier | Variable | European languages |
| Google AI | Free tier | 60 req/min | Multimodal |
| OpenAI | $5 free credit | 3 req/min | General purpose |
| Cohere | Free tier | 100 req/min | RAG, embeddings |

---

## 5. Scalability Design

### 5.1 Horizontal Scaling

```
STATELESS SERVICES:
├── Query Analyzer: Scale horizontally, no shared state
├── Routing Engine: Scale horizontally, stateless decisions
├── Provider Adapter: Scale horizontally, connection pooling
├── User Management: Scale horizontally, session in Redis
├── Billing Engine: Scale horizontally, idempotent operations
└── Analytics Engine: Scale horizontally, event-driven

STATEFUL SERVICES:
├── PostgreSQL: Read replicas, connection pooling
├── Redis: Cluster mode, sharding
└── Pinecone: Managed scaling
```

### 5.2 Performance Targets

| Metric | Target | Scaling Strategy |
|--------|--------|------------------|
| Query response time | <5s (p95) | Parallel provider calls, caching |
| API response time | <500ms (p95) | Edge functions, caching |
| Concurrent users | 1,000+ | Stateless services, connection pooling |
| Queries per second | 100+ | Horizontal scaling, load balancing |
| Uptime | 99.9% | Multi-region, failover |

### 5.3 Caching Strategy

```
CACHE LAYERS:
├── L1: Browser cache (static assets, 24h TTL)
├── L2: Edge cache (API responses, 5min TTL)
├── L3: Application cache (Redis, query results, 1h TTL)
├── L4: Database cache (PostgreSQL, materialized views)
└── L5: Provider cache (response deduplication, 24h TTL)

CACHE INVALIDATION:
├── Time-based: TTL expiration
├── Event-based: User action invalidation
├── Manual: Admin cache clear
└── Version-based: API version invalidation
```

---

## 6. Security Architecture

### 6.1 Authentication Flow

```
USER                    CLERK                  APPLICATION
  │                         │                          │
  │  1. Login request       │                          │
  │────────────────────────>│                          │
  │                         │                          │
  │  2. Authenticate        │                          │
  │<────────────────────────│                          │
  │                         │                          │
  │  3. JWT token           │                          │
  │────────────────────────>│                          │
  │                         │                          │
  │  4. Validate token      │                          │
  │                         │─────────────────────────>│
  │                         │                          │
  │  5. Session created     │                          │
  │                         │<─────────────────────────│
  │                         │                          │
  │  6. Access granted      │                          │
  │<────────────────────────│                          │
```

### 6.2 Authorization Model

```
ROLES:
├── Free User: 50 queries/month, basic features
├── Pro User: Unlimited queries, all features
├── Enterprise: Custom limits, admin features
├── Admin: Platform management, user management
└── Super Admin: Full access, system configuration

PERMISSIONS:
├── query:create - Submit queries
├── query:read - View query history
├── user:read - View own profile
├── user:update - Update own profile
├── billing:read - View billing history
├── billing:update - Manage subscription
├── admin:read - View admin dashboard
├── admin:update - Manage users
└── system:configure - System configuration
```

### 6.3 Data Protection

```
ENCRYPTION AT REST:
├── Database: AES-256 (Supabase managed)
├── File storage: AES-256 (Vercel managed)
├── Backups: AES-256 (encrypted before upload)
└── Secrets: Encrypted in environment variables

ENCRYPTION IN TRANSIT:
├── All API calls: TLS 1.3
├── WebSocket: WSS (WebSocket Secure)
├── Database connections: SSL required
└── Internal services: mTLS (mutual TLS)

DATA ISOLATION:
├── Row-Level Security: PostgreSQL RLS policies
├── Multi-tenant: Account-based isolation
├── API keys: Scoped per account
└── Sessions: Account-bound, time-limited
```

### 6.4 API Security

```
RATE LIMITING:
├── Global: 10,000 requests/minute
├── Per user: 1,000 requests/minute
├── Per IP: 500 requests/minute
├── Per API key: 100 requests/minute
└── Per query: 1 request/second

INPUT VALIDATION:
├── Query length: Max 10,000 characters
├── File size: Max 50MB
├── File types: Whitelist (JPEG, PNG, PDF, DOCX, TXT)
├── SQL injection: Parameterized queries
├── XSS: Input sanitization
└── CSRF: Token-based protection

API KEY MANAGEMENT:
├── Keys scoped per account
├── Keys rotatable
├── Keys revocable
├── Keys logged on use
└── Keys expired after 90 days
```

---

## 7. Deployment Architecture

### 7.1 V1 Deployment (Home Server)

```
┌─────────────────────────────────────────────────────────────┐
│                    HOME SERVER                               │
├─────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  Docker Compose                                      │    │
│  │                                                       │    │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐ │    │
│  │  │  FastAPI     │  │  Celery     │  │  Redis      │ │    │
│  │  │  (Backend)   │  │  (Worker)   │  │  (Cache)    │ │    │
│  │  │  Port: 8000  │  │             │  │  Port: 6379 │ │    │
│  │  └─────────────┘  └─────────────┘  └─────────────┘ │    │
│  │                                                       │    │
│  └─────────────────────────────────────────────────────┘    │
│                                                               │
│  ┌─────────────────────────────────────────────────────┐    │
│  │  Nginx (Reverse Proxy)                               │    │
│  │  • SSL termination                                    │    │
│  │  • Rate limiting                                      │    │
│  │  • Static file serving                                │    │
│  └─────────────────────────────────────────────────────┘    │
│                                                               │
└─────────────────────────────────────────────────────────────┘

EXTERNAL SERVICES:
├── Vercel: Frontend hosting
├── Supabase: PostgreSQL database
├── Upstash: Redis cache
├── Clerk: Authentication
├── Stripe: Payments
├── Sentry: Error tracking
└── PostHog: Analytics
```

### 7.2 V2 Deployment (Cloud)

```
┌─────────────────────────────────────────────────────────────────┐
│                         CLOUD                                    │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  Vercel                                                   │    │
│  │  • Frontend (Next.js)                                     │    │
│  │  • Edge Functions (API gateway)                           │    │
│  │  • Serverless Functions (webhooks)                        │    │
│  └─────────────────────────────────────────────────────────┘    │
│                                                                   │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  Railway                                                  │    │
│  │  • Backend (FastAPI)                                      │    │
│  │  • Worker (Celery)                                        │    │
│  │  • Scheduled tasks                                        │    │
│  └─────────────────────────────────────────────────────────┘    │
│                                                                   │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  Supabase                                                 │    │
│  │  • PostgreSQL database                                    │    │
│  │  • Row-Level Security                                     │    │
│  │  • Real-time subscriptions                                │    │
│  └─────────────────────────────────────────────────────────┘    │
│                                                                   │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  Upstash                                                  │    │
│  │  • Redis cache                                            │    │
│  │  • Rate limiting                                          │    │
│  │  • Session store                                          │    │
│  └─────────────────────────────────────────────────────────┘    │
│                                                                   │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  Cloudflare                                               │    │
│  │  • CDN                                                    │    │
│  │  • DDoS protection                                        │    │
│  │  • DNS management                                         │    │
│  └─────────────────────────────────────────────────────────┘    │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

### 7.3 V3 Deployment (Multi-Region)

```
┌─────────────────────────────────────────────────────────────────┐
│                    MULTI-REGION                                   │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐            │
│  │   US-EAST   │  │   EU-WEST   │  │   APAC      │            │
│  │             │  │             │  │             │            │
│  │ • Vercel    │  │ • Vercel    │  │ • Vercel    │            │
│  │ • Railway   │  │ • Railway   │  │ • Railway   │            │
│  │ • Supabase  │  │ • Supabase  │  │ • Supabase  │            │
│  │   (primary) │  │   (replica) │  │   (replica) │            │
│  └─────────────┘  └─────────────┘  └─────────────┘            │
│                                                                   │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │  Global Services                                          │    │
│  │  • Cloudflare: Global CDN, DDoS, DNS                     │    │
│  │  • Stripe: Global payments                                │    │
│  │  • Clerk: Global auth                                     │    │
│  │  • Sentry: Global error tracking                          │    │
│  └─────────────────────────────────────────────────────────┘    │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

---

*Document version 1.0 — July 2026*
