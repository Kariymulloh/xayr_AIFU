# 🤖 Telegram Bot — Vercel Deploy Qo'llanmasi

## Loyiha tuzilmasi

```
bot/
├── api/
│   └── webhook.py       ← Vercel serverless endpoint
├── bot.py               ← Asosiy bot kodi
├── questions.json       ← Savollar bazasi
├── parse_docx.py        ← DOCX parser
├── requirements.txt     ← Python kutubxonalar
├── vercel.json          ← Vercel konfiguratsiya
├── .gitignore           ← GitHub'ga yuklanmaydigan fayllar
└── .env.example         ← Environment variables namunasi
```

---

## Bosqichlari

### 1-qadam: GitHub repository yaratish

1. github.com ga kiring
2. "New repository" tugmasini bosing
3. Repository nomini kiriting (masalan: telegram-quiz-bot)
4. "Create repository" tugmasini bosing

### 2-qadam: Kodni GitHub'ga yuklash

```bash
cd C:\Users\User\Desktop\bot

git init
git add .
git commit -m "Initial commit: Telegram bot for Vercel"
git remote add origin https://github.com/SIZNING_USERNAME/telegram-quiz-bot.git
git branch -M main
git push -u origin main
```

### 3-qadam: Vercel'da import

1. vercel.com ga kiring
2. GitHub akkauntingiz bilan ro'yxatdan o'ting
3. "Add New Project" tugmasini bosing
4. GitHub repo'ingizni toping va "Import" tugmasini bosing
5. "Deploy" tugmasini bosing

### 4-qadam: Environment Variables

Vercel dashboard: Settings -> Environment Variables

| Name | Value |
|------|-------|
| `BOT_TOKEN` | `8897945342:AAFE9IiXCj_Y0FiP1ES0MtPTSIKg1c_gtqo` |
| SUPPORT_GROUP_ID | 3729066815 |
| MAIN_ADMIN_ID | 5672908862 |
| CHANNEL_USERNAME | @aifu_university |
| CHANNEL_URL | https://t.me/aifu_university |
| WEBHOOK_SECRET | mysecret123 (ixtiyoriy) |

Save -> Redeploy

### 5-qadam: Webhook o'rnatish

Vercel URL'ingizni olib, brauzerda oching:

```
https://api.telegram.org/bot8897945342:AAFE9IiXCj_Y0FiP1ES0MtPTSIKg1c_gtqo/setWebhook?url=https://sizning-loyiha.vercel.app/api/webhook&secret_token=mysecret123
```

Muvaffaqiyatli bo'lsa: {"ok":true,"result":true} ko'rasiz

### 6-qadam: Test

Telegram'da /start yuboring!
