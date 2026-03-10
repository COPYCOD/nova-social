# 🚀 Nova — Деплой онлайн (покрокова інструкція)

## Варіант 1: Railway.app (РЕКОМЕНДУЮ — найпростіше)

### Крок 1 — GitHub
1. Йди на https://github.com → зареєструйся
2. Натисни "+" → "New repository"
3. Назви: `nova-social` → Create repository
4. Натисни "uploading an existing file"
5. Перетягни всі файли з папки `nova/`:
   - app.py
   - requirements.txt
   - Procfile
   - railway.toml
   - render.yaml
   - static/index.html
6. Commit changes

### Крок 2 — Railway
1. Йди на https://railway.app
2. "Start a New Project" → "Deploy from GitHub repo"
3. Авторизуйся через GitHub
4. Вибери репозиторій `nova-social`
5. Railway сам визначить Python і запустить!

### Крок 3 — Домен
1. В Railway → Settings → Networking
2. "Generate Domain" → отримаєш посилання типу:
   `https://nova-social-production.up.railway.app`

✅ Готово! Ділись посиланням з друзями!

---

## Варіант 2: Render.com (теж безкоштовно)

1. https://render.com → Sign Up через GitHub
2. New → Web Service
3. Підключи репозиторій `nova-social`
4. Налаштування:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `python app.py`
   - **Environment:** Python 3
5. Додай змінну середовища:
   - Key: `DATA_DIR`  Value: `/data`
6. Add Disk (для зберігання фото і БД):
   - Mount Path: `/data`
   - Size: 1 GB (безкоштовно)
7. Create Web Service

Отримаєш: `https://nova-social.onrender.com`

⚠️ На безкоштовному Render сервіс "засинає" після 15 хв неактивності.

---

## Варіант 3: VPS (повний контроль, ~$5/міс)

### DigitalOcean / Hetzner / Linode

```bash
# 1. Підключись по SSH
ssh root@твій_IP

# 2. Встанови Python
apt update && apt install python3 python3-pip -y

# 3. Завантаж файли (через scp або git clone)
git clone https://github.com/твій_акаунт/nova-social
cd nova-social

# 4. Встанови залежності
pip3 install -r requirements.txt

# 5. Запусти (постійно через screen)
screen -S nova
python3 app.py
# Ctrl+A, D — щоб вийти із screen

# 6. Налаштуй Nginx (щоб працював порт 80/443)
apt install nginx -y
```

### Nginx конфіг (/etc/nginx/sites-available/nova):
```nginx
server {
    listen 80;
    server_name твій_домен.com;
    
    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }
}
```

---

## 🌐 Власний домен (необов'язково)

1. Купи домен на https://namecheap.com (~$10/рік)
2. В DNS налаштуваннях додай:
   - CNAME → твоя_адреса.railway.app
   або
   - A record → IP твого VPS
3. В Railway/Render → Settings → Custom Domain
4. Введи свій домен → отримай SSL автоматично

---

## ❓ Проблеми?

**"Module not found"** → `pip install -r requirements.txt`

**"Port already in use"** → `kill $(lsof -t -i:5000)`

**Фото не зберігаються на Render** → переконайся що додав Disk з mount path `/data`

**WebSocket не працює** → переконайся що в Nginx є `proxy_set_header Upgrade`
