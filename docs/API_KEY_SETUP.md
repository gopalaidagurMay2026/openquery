# API Key Setup Guide

> How to get free API keys for all providers (no credit card required)

---

## Quick Reference

| Provider | Free Tier | Sign Up URL | Time |
|----------|-----------|-------------|------|
| Groq | Unlimited (rate limited) | https://console.groq.com | 2 min |
| Google AI Studio | 1500 req/day | https://aistudio.google.com | 2 min |
| Mistral | 1B tokens/month | https://console.mistral.ai | 2 min |
| Cerebras | 1M tokens/day | https://cloud.cerebras.ai | 2 min |
| NVIDIA NIM | 1000 credits | https://build.nvidia.com | 3 min |
| SambaNova | $5 credits | https://cloud.sambanova.ai | 2 min |
| Fireworks AI | 10 RPM free | https://fireworks.ai | 2 min |
| HuggingFace | 3000 req/day | https://huggingface.co | 2 min |
| OpenRouter | 28+ free models | https://openrouter.ai | 2 min |

---

## Step-by-Step for Each Provider

### 1. Groq (Already Configured ✅)

**Free tier:** Unlimited requests (rate limited: 30 RPM)

1. Go to https://console.groq.com
2. Sign up with Google/GitHub/Email
3. Go to **API Keys** → **Create API Key**
4. Copy the key (starts with `gsk_`)
5. Add to `backend/.env`:
   ```
   GROQ_API_KEY=gsk_your_key_here
   ```

---

### 2. Google AI Studio

**Free tier:** 1500 requests/day, 1M tokens/day

1. Go to https://aistudio.google.com
2. Sign in with Google account
3. Click **"Get API key"** in the left sidebar
4. Click **"Create API key"**
5. Copy the key
6. Add to `backend/.env`:
   ```
   GOOGLE_AI_API_KEY=your_key_here
   ```

---

### 3. Mistral AI

**Free tier:** 1 billion tokens/month

1. Go to https://console.mistral.ai
2. Sign up with Google/GitHub/Email
3. Go to **API Keys** → **Create new key**
4. Copy the key
5. Add to `backend/.env`:
   ```
   MISTRAL_API_KEY=your_key_here
   ```

---

### 4. Cerebras

**Free tier:** 1M tokens/day

1. Go to https://cloud.cerebras.ai
2. Sign up with Google/GitHub/Email
3. Go to **API Keys** → **Generate API Key**
4. Copy the key
5. Add to `backend/.env`:
   ```
   CEREBRAS_API_KEY=your_key_here
   ```

---

### 5. NVIDIA NIM

**Free tier:** 1000 credits (enough for thousands of queries)

1. Go to https://build.nvidia.com
2. Sign up with Google/GitHub/Email
3. Go to **API Keys** → **Generate Key**
4. Copy the key
5. Add to `backend/.env`:
   ```
   NVIDIA_API_KEY=your_key_here
   ```

---

### 6. SambaNova

**Free tier:** $5 credits

1. Go to https://cloud.sambanova.ai
2. Sign up with Google/GitHub/Email
3. Go to **API Keys** → **Create API Key**
4. Copy the key
5. Add to `backend/.env`:
   ```
   SAMBANOVA_API_KEY=your_key_here
   ```

---

### 7. Fireworks AI

**Free tier:** 10 RPM free

1. Go to https://fireworks.ai
2. Sign up with Google/GitHub/Email
3. Go to **API Keys** → **Create API Key**
4. Copy the key
5. Add to `backend/.env`:
   ```
   FIREWORKS_API_KEY=your_key_here
   ```

---

### 8. HuggingFace

**Free tier:** 3000 requests/day

1. Go to https://huggingface.co
2. Sign up with Google/GitHub/Email
3. Go to **Settings** → **Access Tokens** → **New token**
4. Select **"Read"** permission
5. Copy the token
6. Add to `backend/.env`:
   ```
   HUGGINGFACE_API_KEY=your_key_here
   ```

---

### 9. OpenRouter

**Free tier:** 28+ free models

1. Go to https://openrouter.ai
2. Sign up with Google/GitHub/Email
3. Go to **Keys** → **Create Key**
4. Copy the key
5. Add to `backend/.env`:
   ```
   OPENROUTER_API_KEY=your_key_here
   ```

---

## Testing After Adding Keys

### Test a single provider:
```bash
cd .
python3 test_providers.py groq google_ai mistral
```

### Test all configured providers:
```bash
python3 test_providers.py
```

### Test via the API:
```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{"query": "Hello, how are you?"}'
```

### Test via the console:
1. Start backend: `cd backend && python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000`
2. Open `test_console.html` in browser
3. Type a query and press Enter

---

## Troubleshooting

### "Illegal header value" error
The API key is empty or contains invalid characters. Check the `.env` file.

### "401 Unauthorized" error
The API key is invalid. Regenerate it on the provider's website.

### "429 Too Many Requests" error
You've hit the rate limit. Wait a minute and try again.

### Provider returns empty response
Check if the model name is correct in `providers.py`.

### Provider returns mock response despite having key
Restart the backend after adding the key to `.env`.

---

*Guide version 1.0 — July 12, 2026*
