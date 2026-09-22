# 🚀 Deployment Guide - StockSense-AI

This guide covers deploying the complete StockSense-AI application across multiple platforms:
- **Frontend**: Vercel
- **Backend**: Render
- **Database**: Supabase (PostgreSQL)

## 📋 Prerequisites

Before starting, ensure you have:
- GitHub account with the repo pushed
- Vercel account (sign up at https://vercel.com)
- Render account (sign up at https://render.com)
- Supabase account (sign up at https://supabase.com)
- All API keys ready (Finnhub, Groq)

---

## 🗄️ Step 1: Set Up Supabase Database

### 1.1 Create Supabase Project

1. Go to https://supabase.com and sign in
2. Click **"New Project"**
3. Fill in details:
   - **Name**: `stocksense-ai`
   - **Database Password**: Use a strong password (save it!)
   - **Region**: Choose closest to your location
4. Click **Create new project** and wait for setup

### 1.2 Get Connection Details

1. In Supabase dashboard, go to **Settings** → **Database**
2. Copy the connection string under "Connection pooling" or "Connection string"
3. It should look like:
   ```
   postgresql://postgres:PASSWORD@db.PROJECT_ID.supabase.co:5432/postgres
   ```
4. Save this for later (needed for Render)

### 1.3 Initialize Database Schema

The database tables will be auto-created when your backend starts (FastAPI handles this via SQLAlchemy).

### 1.4 Enable Supabase Auth

The app uses Supabase Auth to gate the expensive endpoints only — running a
live AI analysis (`/stocks/analyze/{symbol}`) and the bulk pipeline run
(`POST /pipeline/run`). Browsing the dashboard and viewing a stock's last
stored analysis stay public.

1. In the Supabase dashboard, go to **Authentication** → **Providers**.
2. **Email** is on by default — leave it enabled for email/password sign-up.
3. Enable **Google**:
   - Follow Supabase's [Google guide](https://supabase.com/docs/guides/auth/social-login/auth-google)
     to create an OAuth client in Google Cloud Console.
   - Add the **Authorized redirect URI** Supabase shows on that page
     (`https://PROJECT_ID.supabase.co/auth/v1/callback`) to the Google client.
   - Paste the Google **Client ID** and **Client Secret** into Supabase and save.
4. Under **Authentication** → **URL Configuration**, add your deployed
   frontend URL (and `http://localhost:5173` for local dev) to **Redirect URLs**.
5. Go to **Settings** → **API** and copy:
   - **Project URL** → used as `SUPABASE_URL` (backend) and `VITE_SUPABASE_URL` (frontend)
   - **anon public** key → used as `VITE_SUPABASE_ANON_KEY` (frontend only —
     never put this or any Supabase key in the backend's env as a secret,
     it's meant to be public)

The backend never needs a Supabase secret key: it verifies tokens by fetching
the project's public JWKS from `SUPABASE_URL`, the same way any OAuth resource
server verifies a JWT.

---

## 🎨 Step 2: Deploy Frontend on Vercel

### 2.1 Push Frontend to GitHub

Make sure your frontend code is committed:

```bash
cd frontend
git add .
git commit -m "Prepare frontend for Vercel deployment"
git push origin main
```

### 2.2 Connect to Vercel

1. Go to https://vercel.com/new
2. Click **Import Git Repository**
3. Find and select your `StockSense-AI` repository
4. Click **Import**

### 2.3 Configure Vercel Project

1. **Project Name**: `stocksense-ai-frontend` (or your choice)

2. **Framework Preset**: Select **Vite** from dropdown

3. **Root Directory**: Set to `frontend`

4. **Build Command**: (should auto-detect)
   ```
   npm install && npm run build
   ```

5. **Output Directory**: `dist`

6. **Environment Variables**: Add these
   ```
   VITE_API_BASE_URL=https://your-backend.onrender.com
   VITE_SUPABASE_URL=https://your-project-id.supabase.co
   VITE_SUPABASE_ANON_KEY=your_supabase_anon_key
   ```
   (Replace `VITE_API_BASE_URL` with your backend's base URL, no `/api/v1` suffix — the frontend appends that itself. Names must match exactly — `frontend/src/services/api.js` and `frontend/vercel.json` read `VITE_API_BASE_URL`; `frontend/src/lib/supabaseClient.js` reads the two Supabase vars. Omitting the Supabase pair is fine — sign-in simply stays disabled and the app runs as before.)

7. Click **Deploy**

### 2.4 After Deployment

- Vercel will provide your frontend URL (e.g., `https://stocksense-ai.vercel.app`)
- Every git push to `main` will auto-redeploy

---

## ⚙️ Step 3: Deploy Backend on Render

### 3.1 Prepare Backend for Render

#### 3.1.1 Create `render.yaml` config

Create `backend/render.yaml`:

```yaml
services:
  - type: web
    name: stocksense-ai-api
    env: python
    plan: free
    buildCommand: pip install -r requirements.txt
    startCommand: uvicorn main:app --host 0.0.0.0 --port $PORT
    envVars:
      - key: DATABASE_URL
        fromDatabase:
          name: stocksense_db
          property: connectionString
      - key: FINNHUB_API_KEY
        scope: all
        sync: false
      - key: GROQ_API_KEY
        scope: all
        sync: false
      - key: BACKEND_CORS_ORIGINS
        value: '["https://your-frontend-url.vercel.app"]'

databases:
  - name: stocksense_db
    plan: free
    databaseName: postgres
    user: postgres
    region: oregon
```

#### 3.1.2 Create `.renderignore`

Create `backend/.renderignore`:

```
__pycache__
*.py[cod]
.venv
.env
.DS_Store
*.db
```

#### 3.1.3 `requirements.txt`

`backend/requirements.txt` already lists everything the app needs (fastapi, uvicorn, SQLAlchemy, apscheduler, groq, yfinance, etc.) — nothing to add here.

#### 3.1.4 Push to GitHub

```bash
cd backend
git add render.yaml .renderignore
git commit -m "Add Render deployment config"
git push origin main
```

### 3.2 Deploy to Render

1. Go to https://render.com and sign in
2. Click **New +** → **Web Service**
3. Click **Connect a repository**
4. Select your StockSense-AI repo
5. Fill in details:
   - **Name**: `stocksense-ai-api`
   - **Branch**: `main`
   - **Root Directory**: `backend`
   - **Environment**: `Python 3`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`

6. **Add Environment Variables**:
   ```
   FINNHUB_API_KEY=<your-key>
   GROQ_API_KEY=<your-key>
   BACKEND_CORS_ORIGINS=["https://your-frontend-url.vercel.app"]
   DATABASE_URL=postgresql://postgres:PASSWORD@db.PROJECT_ID.supabase.co:5432/postgres
   SUPABASE_URL=https://your-project-id.supabase.co
   AUTH_REQUIRED=true
   ```
   `SUPABASE_URL` is the same Project URL from step 1.4 — the backend uses it
   only to verify tokens (fetches the public JWKS), no secret key needed.
   `AUTH_REQUIRED=true` makes the gated endpoints fail closed if this var is
   ever missing, instead of silently running with auth off.

7. **Plan**: Select **Free**
8. Click **Create Web Service**

### 3.3 Monitor Deployment

- Render will show build logs in real-time
- Wait for "Your service is live" message
- Your backend URL will be `https://stocksense-ai-api.onrender.com`

---

## ⚡ Step 3 (alternative): Deploy Backend on Vercel instead of Render

Vercel can also run the FastAPI backend as Python serverless functions. This
works, but has real trade-offs vs. Render — read the caveats before choosing it.

### Caveats specific to serverless

- **No background scheduler.** A serverless function is a fresh, short-lived
  process per request — the in-process nightly job (`pipeline/scheduler.py`)
  is automatically disabled when `VERCEL=1` is set (Vercel sets this for you).
  Instead, `vercel.json` at the repo root defines a **Vercel Cron** that hits
  `GET /api/v1/pipeline/run` once a day. Cron Jobs require a **Pro** plan.
- **No local SQLite persistence.** The deployment bundle's filesystem is
  read-only, and `/tmp` doesn't persist across invocations. **You must set
  `DATABASE_URL` to a real Postgres instance (e.g. the Supabase one from Step
  1)** — otherwise the app falls back to a `/tmp` SQLite file that resets on
  every cold start (it won't crash, but nothing you write will stick).
- **Cold starts** add latency to the first request after idle, and each LLM +
  yfinance call in `/stocks/analyze/{symbol}` can take several seconds —
  `vercel.json` raises `maxDuration` to 60s for this function, which also
  requires a paid plan (Hobby caps at 10s).

### 3.3-alt.1 Create the Vercel project

1. Go to https://vercel.com/new and import the `StockSense-AI` repo as a
   **new, separate project** from the frontend one (don't reuse the frontend
   project — one Vercel project = one deployment target here).
2. **Root Directory**: leave it at the repo root (this project relies on the
   root-level `pyproject.toml`, `requirements.txt`, and `vercel.json` to find
   `backend/main.py`). If you'd rather not have those root-level files, set
   **Root Directory** to `backend` instead and delete them — either works,
   pick one.
3. **Framework Preset**: Other (Vercel auto-detects the FastAPI `app` via
   `pyproject.toml`'s `[tool.vercel] entrypoint`).
4. **Environment Variables**:
   ```
   DATABASE_URL=postgresql://postgres:PASSWORD@db.PROJECT_ID.supabase.co:5432/postgres
   GROQ_API_KEY=your_groq_api_key
   FINNHUB_API_KEY=your_finnhub_api_key
   BACKEND_CORS_ORIGINS=["https://your-frontend-url.vercel.app"]
   CRON_SECRET=<generate a random string>
   SUPABASE_URL=https://your-project-id.supabase.co
   AUTH_REQUIRED=true
   ```
   `CRON_SECRET` is optional but recommended — Vercel automatically signs its
   own cron requests with it, so `GET /api/v1/pipeline/run` rejects anyone
   else who tries to call it and burn your API quota.
5. Click **Deploy**. Your backend URL will be
   `https://<project-name>.vercel.app`.

If you previously saw `Error: No FastAPI entrypoint found in default
locations` — that's exactly what the root `pyproject.toml` fixes; make sure
it's committed and deployed.

---

## 🔗 Step 4: Connect Frontend to Backend

### 4.1 Update Vercel Environment Variable

1. Go to your Vercel project → **Settings** → **Environment Variables**
2. Update `VITE_API_BASE_URL` (no `/api/v1` suffix — the frontend appends that itself):
   ```
   https://stocksense-ai-api.onrender.com
   ```
3. If you set up Supabase Auth (step 1.4), also add `VITE_SUPABASE_URL` and
   `VITE_SUPABASE_ANON_KEY` here if you haven't already (step 2.3.6).
4. Redeploy frontend:
   ```bash
   git push origin main
   ```
   (Vercel auto-redeploys)

### 4.2 Update CORS in Backend

1. Go to Render dashboard
2. Find your `stocksense-ai-api` service
3. Click **Environment** 
4. Update `BACKEND_CORS_ORIGINS`:
   ```json
   ["https://stocksense-ai-frontend.vercel.app"]
   ```
5. Service auto-restarts

---

## ✅ Testing Deployment

### Test Backend

```bash
# Check health
curl https://stocksense-ai-api.onrender.com/health

# Check API docs
https://stocksense-ai-api.onrender.com/docs
```

### Test Frontend

1. Open `https://your-frontend-url.vercel.app`
2. Navigate to Dashboard
3. Verify data loads from API
4. Check browser console for errors

### Test Auth (if Supabase Auth is configured)

1. Without signing in, open a stock's detail page — it should load the last
   stored analysis (or demo data) without prompting for sign-in.
2. Click **Sign in** in the header, create an account or use Google, and confirm
   the header now shows your email.
3. Click **Run live analysis** — it should call `/stocks/analyze/{symbol}`
   successfully. Signing out and trying the same button should reopen the sign-in modal.
4. `curl -i https://your-backend-url/api/v1/stocks/analyze/TCS.NS` with no
   `Authorization` header should return `401 Unauthorized`.

### Check Logs

**Render Backend Logs**:
- Dashboard → Service → **Logs** tab

**Vercel Frontend Logs**:
- Dashboard → Deployments → Click deployment → **Logs**

---

## 🔧 Production Configurations

### Render Database Connections

If using Render's managed PostgreSQL instead of Supabase:

1. Create database in Render
2. Copy connection string
3. Set as `DATABASE_URL` environment variable
4. Remove `SQLITE_URL` from production

### API Rate Limits

Monitor your API usage:
- **Groq API**: Free tier available at https://console.groq.com/
- **Finnhub**: Monitor at https://finnhub.io/dashboard
- **Groq**: Free tier available at https://console.groq.com/

---

## 🚨 Common Issues & Troubleshooting

### Issue: Frontend Can't Connect to Backend

**Symptoms**: CORS errors, network timeout

**Solutions**:
1. Check `BACKEND_CORS_ORIGINS` includes your frontend URL
2. Verify backend is running: `curl https://your-backend/health`
3. Check frontend `.env` has correct API URL
4. Restart both services

### Issue: Database Connection Failed

**Symptoms**: 500 errors, connection refused

**Solutions**:
1. Verify `DATABASE_URL` is correct in Render
2. Check Supabase project is active
3. Test connection locally with same URL
4. Check firewall/IP restrictions in Supabase

### Issue: Vercel Build Fails

**Symptoms**: Build error in deployment logs

**Solutions**:
```bash
# Test locally
cd frontend
npm install
npm run build
```

### Issue: Render Build Timeout

**Symptoms**: Build takes too long, times out

**Solutions**:
1. Optimize `requirements.txt` - remove unused packages
2. Use `pip install --no-cache-dir` if available
3. Consider upgrading Render plan

### Issue: Cold Start / Slow First Load

- Free Render tier spins down after 15 min of inactivity
- First request after spin-down takes 10-30 seconds
- Upgrade to paid plan for always-on service

### Issue: "Run live analysis" always fails with 401, even signed in

**Solutions**:
1. Confirm `VITE_SUPABASE_URL` on the frontend and `SUPABASE_URL` on the
   backend point at the **same** Supabase project — a token from one project
   will never verify against another's JWKS.
2. Open browser dev tools → Network → the failing request → check the
   `Authorization: Bearer ...` header is actually present. If it's missing,
   the session may have expired; sign out and back in.
3. Check the backend's startup log line `Supabase Auth: ...` — if it says
   `DISABLED`, `SUPABASE_URL` isn't reaching the backend process.

### Issue: Sign-in button doesn't appear at all

This is expected, not a bug, when `VITE_SUPABASE_URL` / `VITE_SUPABASE_ANON_KEY`
aren't set on the frontend — auth is fully optional, and the app runs with
every endpoint open (matching pre-auth behavior) rather than breaking the UI.

---

## 📊 Monitoring & Maintenance

### Set Up Monitoring

1. **Render Alerts**:
   - Go to Service → Settings → Notifications
   - Enable email alerts for build failures

2. **Uptime Monitoring**:
   - Use free services like UptimeRobot
   - Monitor `https://your-backend/health`

### Regular Maintenance

1. **Review Logs Weekly**: Check for errors
2. **Update Dependencies**: Periodically update `requirements.txt`
3. **Monitor API Usage**: Track Finnhub and Groq quotas
4. **Database Backups**: Enable Supabase automatic backups

---

## 🔄 Continuous Deployment

Both Vercel and Render support auto-deployment on git push:

1. **Push to GitHub**:
   ```bash
   git push origin main
   ```

2. **Frontend Auto-Deploys**: Vercel watches `frontend/` changes
3. **Backend Auto-Deploys**: Render watches `backend/` changes

---

## 💰 Cost Breakdown

| Service | Free Tier | Cost |
|---------|-----------|------|
| **Vercel** | 10GB bandwidth/month | $20/month (Pro) |
| **Render** | 500 hours/month (web) | $7/month (starter) |
| **Supabase** | 500MB storage, 2GB bandwidth | $25/month (pro) |
| **Finnhub** | Free tier available | ~$9-99/month (paid) |
| **Groq API** | Free tier available | Free |

**Estimated Monthly Cost (Development)**: $0-50/month

---

## 🎉 Next Steps

1. ✅ Set up Supabase database
2. ✅ Deploy frontend to Vercel
3. ✅ Deploy backend to Render
4. ✅ Connect frontend to backend
5. ✅ Test all features
6. ✅ Monitor logs and performance

Your StockSense-AI is now live! 🚀

---

## 📞 Support & Resources

- **Vercel Docs**: https://vercel.com/docs
- **Render Docs**: https://render.com/docs
- **Supabase Docs**: https://supabase.com/docs
- **FastAPI Deployment**: https://fastapi.tiangolo.com/deployment/
