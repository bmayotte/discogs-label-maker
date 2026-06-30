# Deploying to Render.com

## Prerequisites
- Render.com account (workspace ID: tea-d91u0j8js32c73a2hsi0)
- GitHub account (to push your code)
- Discogs API credentials

## Step 1: Push to GitHub

1. Initialize git repository (if not already done):
```bash
cd c:\Users\bmayo\Downloads\discogs-labels\discogs-labels
git init
git add .
git commit -m "Initial commit - Discogs Label Maker"
```

2. Create a new repository on GitHub:
   - Go to https://github.com/new
   - Name it: `discogs-label-maker`
   - Don't initialize with README (we already have files)
   - Click "Create repository"

3. Push to GitHub:
```bash
git remote add origin https://github.com/YOUR_USERNAME/discogs-label-maker.git
git branch -M main
git push -u origin main
```

## Step 2: Deploy on Render

### Option A: Using render.yaml (Recommended)

1. Go to https://dashboard.render.com/
2. Click "New" → "Blueprint"
3. Connect your GitHub repository
4. Render will automatically detect the `render.yaml` file
5. Click "Apply" to create the service

### Option B: Manual Setup

1. Go to https://dashboard.render.com/
2. Click "New" → "Web Service"
3. Connect your GitHub repository
4. Configure:
   - **Name**: discogs-label-maker
   - **Runtime**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `gunicorn run:app`

## Step 3: Configure Environment Variables

In your Render dashboard, go to your service → Environment tab and add:

**Required:**
- `SECRET_KEY`: (auto-generated or use your own random string)
- `DISCOGS_TOKEN`: Your Discogs personal access token
- `DISCOGS_USERNAME`: Your Discogs username

**Optional:**
- `DISCOGS_CONSUMER_KEY`: (if using OAuth)
- `DISCOGS_CONSUMER_SECRET`: (if using OAuth)
- `MUSIC_ROOTS`: (leave empty for web deployment)

## Step 4: Get Your Discogs API Credentials

If you don't have them yet:

1. Go to https://www.discogs.com/settings/developers
2. Click "Generate new token"
3. Copy the token and add it to Render environment variables

## Step 5: Deploy!

- If using Blueprint: Render deploys automatically
- If manual: Click "Manual Deploy" → "Deploy latest commit"

Your app will be available at: `https://discogs-label-maker.onrender.com`

## Troubleshooting

### Build fails
- Check the build logs in Render dashboard
- Verify `requirements.txt` is correct
- Ensure Python version is compatible

### App crashes on startup
- Check environment variables are set correctly
- View logs in Render dashboard
- Verify `run.py` and `Procfile` are correct

### 502 Bad Gateway
- Check if the app is binding to `0.0.0.0` and the correct port
- Render automatically sets the PORT environment variable

## Updates

To update your deployed app:
1. Make changes locally
2. Commit and push to GitHub
3. Render will automatically redeploy (if auto-deploy is enabled)

Or manually trigger a deploy from the Render dashboard.
