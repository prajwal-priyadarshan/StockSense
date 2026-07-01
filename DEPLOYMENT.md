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
   VITE_API_URL=https://your-backend.onrender.com/api/v1
   ```
   (Replace with your Render backend URL once deployed)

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

#### 3.1.3 Update `requirements.txt`

Ensure your `backend/requirements.txt` is complete:

```
fastapi==0.104.1
uvicorn[standard]==0.24.0
pydantic==2.5.0
pydantic-settings==2.1.0
python-dotenv==1.0.0
SQLAlchemy==2.0.23
psycopg2-binary==2.9.9
alembic==1.12.1
apscheduler==3.10.4

langchain==0.1.0
pandas==2.1.3
numpy==1.26.2
requests==2.31.0
feedparser==6.0.10
trafilatura==1.6.3
yfinance==0.2.32
beautifulsoup4==4.12.2
praw==7.7.0
vaderSentiment==3.3.2
groq==0.4.1
```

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
   ```

7. **Plan**: Select **Free**
8. Click **Create Web Service**

### 3.3 Monitor Deployment

- Render will show build logs in real-time
- Wait for "Your service is live" message
- Your backend URL will be `https://stocksense-ai-api.onrender.com`

---

## 🔗 Step 4: Connect Frontend to Backend

### 4.1 Update Vercel Environment Variable

1. Go to your Vercel project → **Settings** → **Environment Variables**
2. Update `VITE_API_URL`:
   ```
   https://stocksense-ai-api.onrender.com/api/v1
   ```
3. Redeploy frontend:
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
