# Bihar SI Mains Pro — 100% Automatic Personal Setup (5-Minute Guide)

Yeh aapka personal **Bihar SI Mains Pro** repository hai jo har roz shaam **4:45 PM IST** par **GitHub Actions + Gemini API** se **100 naye bilingual BPSSC 2026 pattern questions** generate karta hai (exact 25-A / 25-B / 25-C / 25-D balanced answers), **4:55 PM** par aapke **Telegram** par alert bhejta hai, aur **5:00 PM** par aapke hosted web app (`index.html`) mein automatically load ho jata hai — bilkul free!

## Step 1: GitHub Repository Banayein & Files Upload Karein
1. [GitHub.com](https://github.com/new) par ek naya repository banayein (naam rakhein: `bihar-si-mains-pro`, **Public** rakhein taaki free GitHub Pages chale).
2. Is ZIP ke andar ki sabhi files (`index.html`, `requirements.txt`, `scripts/`, `.github/`, `README.md`) ko repo ke root mein upload/push kar dein.

## Step 2: Free API Keys & Telegram Bot Setup
1. **Gemini API Key (Free Tier):**
   - [Google AI Studio](https://aistudio.google.com/apikey) par jayein aur **"Create API key"** par click karke key copy karein.
2. **Telegram Bot (4:55 PM Alert ke liye):**
   - Telegram mein `@BotFather` search karein → `/newbot` bhejein → bot ka naam rakhein → aapko `TELEGRAM_BOT_TOKEN` mil jayega.
   - Apne naye bot ko Telegram par open karke **Start** (ya "Hi") bhejein.
   - Apna `TELEGRAM_CHAT_ID` paane ke liye `@userinfobot` ko message bhejein (numeric ID copy karein).

## Step 3: GitHub Secrets Add Karein
Apne GitHub repo mein **Settings → Secrets and variables → Actions → New repository secret** mein yeh 4 secrets add karein:
- `GEMINI_API_KEY` → Aapki Google AI Studio key
- `TELEGRAM_BOT_TOKEN` → BotFather se mila token
- `TELEGRAM_CHAT_ID` → Aapka numeric Telegram Chat ID
- `APP_URL` → `https://<aapka-github-username>.github.io/bihar-si-mains-pro/`

## Step 4: GitHub Pages On Karein (Phone par App jaisa chalane ke liye)
1. Repo ke **Settings → Pages** mein jayein.
2. **Source** ko `Deploy from a branch` aur Branch ko `main` / `/ (root)` select karke **Save** karein.
3. 1 minute mein aapka app `https://<aapka-github-username>.github.io/bihar-si-mains-pro/` par live ho jayega.
4. Phone ke Chrome/Safari mein yeh link kholein aur **"Add to Home Screen"** kar lein!

## Step 5: Pehla Test Run Karein
1. Repo ke **Actions** tab mein jayein → **"Daily 5 PM Bihar SI Mains Set"** par click karein → **"Run workflow"** dabayein.
2. 30–60 second mein `sets/latest.json` aur `sets/YYYY-MM-DD.json` ban jayegi, aapke Telegram par alert aayega, aur aapke app mein naya 100-question set automatically dikhne lagega!
