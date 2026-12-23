# Free Deployment Guide — Option 1 (Neon + Render + Vercel)

Deploy **Brahma** for **$0/month** in ~10 minutes.

## 1. Free PostgreSQL Database — Neon
1. Create a free project at **https://neon.tech** (choose PostgreSQL 17).
2. Copy the connection string and make sure it starts with `postgresql+psycopg://` (add `?sslmode=require` at the end if not already present).

## 2. Free Backend API — Render
1. Push this repo to **GitHub** (`.env` is safely ignored by `.gitignore` — never push secrets!).
2. Go to **https://render.com** → **New → Blueprint** → select your GitHub repo. It automatically reads `render.yaml`.
3. Paste these environment variables in Render (from your local `services/api/.env`):
   - `DATABASE_URL` = your Neon `postgresql+psycopg://...` string
   - `PUBLIC_ORIGIN` = your Vercel URL (e.g. `https://brahma.vercel.app`)
   - `YOUTUBE_API_KEY`
   - `TYPESAFE_API_KEY`
   - `LLM_API_KEY`
   - `EMAIL_API_KEY` (your Resend key)
4. Deploy and wait for `https://YOUR-SERVICE.onrender.com/api/v1/health/live` to return `{"status":"ok"}`.

## 3. Free Frontend — Vercel
1. Open `apps/web/vercel.json` and replace `https://YOUR-RENDER-SERVICE.onrender.com` with your real Render URL.
2. Push that change to GitHub.
3. Go to **https://vercel.com** → **Add New Project** → import your GitHub repo:
   - **Root Directory:** `apps/web`
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
4. Click **Deploy**.
5. Copy your live Vercel URL and set `PUBLIC_ORIGIN` on Render to match it.

## Important Free-Tier Notes
- **Render free tier** sleeps after ~15 minutes idle (first load takes ~30–50 seconds to wake up).
- **Resend `onboarding@resend.dev`** can only send test emails to **your own Resend signup email**. Add & verify a custom domain in Resend when you're ready to email real brands/agencies.
- **Security:** Never commit `.env` files. Rotate any API keys previously pasted into chat whenever convenient.
