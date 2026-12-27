# Olam bot 🤖

Telegram bot: `/start` bosilganda salom xabari va boshqa buyruqlar.
Polling + health endpoint (`/health`) — server uxlamaydigan holda ishlash uchun.

## Funksiyalar

- `/start` — salomlashish xabari (ism bilan) + klaviatura
- `/help` yoki "ℹ️ Yordam" — buyruqlar ro'yxati
- `🏠 Menyu` — bosh sahifaga qaytish
- `👥 Guruhim` — shaxsiy chatda: **bot qo'shilgan guruhlar ro'yxati** → guruhni bossangiz
  uning sozlamalari (panel) shu yerda ochiladi; guruh ichida: shu guruhning holati
- Guruhga qo'shilganda bot **hech narsa yozmaydi** — hamma narsa buyruq bilan (`/guard`, `/mafiya`)
- `GET /health` — tashqi ping uchun (UptimeRobot va h.k.)

## 🛡 Guruh va kanallarni boshqarish (`api/modules/guard`)

Bot guruhga **administrator** qilib qo'shilsa ishlaydi
(*xabarlarni o'chirish* + *a'zolarni cheklash* huquqi bilan).

| Imkoniyat | Buyruq / sozlama |
|---|---|
| Reklama, spam, flood, APK va havolalarni avtomatik o'chirish | `/guard` paneli (🔗 havolalar, 📦 fayl, 🌊 flood, 🔁 takror) |
| Taqiqlangan so'zlar | `/badword add so'z`, `/badword del so'z`, `/badwords` |
| Ogohlantirish → mute → ban | `/warn`, `/mute [daqiqa]`, `/ban`, `/unmute`, `/unban`, `/warns`, `/resetwarn` |
| 🤖 Captcha (botlardan himoya) | avtomatik; `/captcha on|off`, `/captcha test` |
| 👋 Salomlashuv / xayrlashuv | `/setwelcome matn`, `/setgoodbye matn` (`{name}`, `{chat}`) |
| 🧹 Kirdi-chiqdi xabarlarini tozalash | panelda "🧹 Xizmat" |
| ⏰ Rejali xabarlar | `/rejalash 2h matn`, `/rejalash har 6h matn`, `/rejalar`, `/bekorreja 1` |
| Qoidalar | `/setrules matn`, `/rules` |
| Jurnal va statistika | `/log`, `/stats` |
| Xabarni qo'lda o'chirish | `/del` (javob qilib) |

Holat `guard.json` faylida saqlanadi — `GH_TOKEN` + `STATE_REPO` (maxfiy repo).
Muhit sozlanmasa xotira rejimida ishlaydi (test uchun).

Testlar: `python test_guard.py` (60 ta, tarmoqsiz).
Vaqtga bog'liq ishlar (captcha muddati, rejali xabarlar) `tick()` da — har yangilanishda va `GET /tick` da bajariladi.

## 🎵 Musiqa (`api/modules/music`)

- **Pastki «🎵 Musiqa» tugmasi** bosilganda bot «qo'shiqchi yoki qo'shiq nomini yozing»
  deb so'raydi; keyingi matn (10 daqiqa ichida) qidiruvga ketadi. Tugmasiz yozilgan
  oddiy matn qidiruvga ketmaydi. Yoki to'g'ridan-to'g'ri: `/musiqa <nom>`.
  - manbalar: **Deezer** (litsenziyalangan 30 sek preview), **iTunes** (zaxira),
    **Audius** (bepul to'liq treklar), **Jamendo** (`JAMENDO_ID` bo'lsa — CC to'liq
    treklar), **Internet Archive** (faqat CC/ochiq litsenziyali to'liq yozuvlar).
  - har bir natijada **🎧 To'liq versiya (YouTube Music)** havolasi bor.
  - YouTube'dan yuklab olish (ripping) **qo'shilmagan**: platforma qoidalariga zid
    va mualliflik huquqi xavfi bor. To'liq musiqa faqat qonuniy manbalardan olinadi.
- **Ovozli xabar / audio** → qo'shiqni aniqlash («Shazam»).
  Buning uchun `AUDD_TOKEN` muhit o'zgaruvchisi kerak (audd.io — bepul sinov tokeni).
  Kalit bo'lmasa bot buni xabar qiladi.
- Audio Telegram'ga **havola orqali** yuboriladi — Vercel'ning 4.5 MB limiti muammo emas.

Testlar: `python test_music.py` (22 ta, tarmoqsiz — Deezer/Audius/AudD mock).

## Lokal ishga tushirish

```bash
pip install -r requirements.txt
export TELEGRAM_TOKEN="123456:ABC..."   # BotFather'dan olingan token
python bot.py
```

## Render'da deploy (bepul, karta kerak emas)

1. [render.com](https://render.com) → **GitHub** bilan kiring
2. **New → Web Service** → `olam-bot` repo'sini tanlang
3. Plan: **Free** (512 MB)
4. Environment → **Add Environment Variable**:
   - `TELEGRAM_TOKEN` = BotFather'dan olingan token
5. **Create Web Service** → deploy boshlanadi
6. Servis URL'sini oling (masalan `https://olam-bot.onrender.com`)

## Server uxlamay uchun (muhim!)

Render bepul servisi 15 daqiqada hech kim kirmasa uxlaydi.
Uni uyg'oniq tutish uchun:

1. [uptimerobot.com](https://uptimerobot.com) → bepul hisob oching
2. **Add New Monitor** → Type: **HTTP(s)** → URL: `https://sizning-url.onrender.com/health`
3. Interval: **5 minutes**

Har 5 daqiqada ping kelgani uchun servis hech qachon uxlamaydi
(oyiga ~730 soat — bepul 750 soatga sig'adi).

## Telegram'da botni ulash

1. [@BotFather](https://t.me/BotFather) → `/mybots` → botingiz
2. **Bot Settings** → orqali kerakli sozlamalarni o'zgartiring
3. Botga `/start` yozing — salom xabari kelishi kerak
