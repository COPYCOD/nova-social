# 🚀 Nova — Інструкція запуску

## Що це?
Повноцінна соцмережа з Flask бекендом + SQLite базою даних.
Різні люди можуть реєструватись і спілкуватись в реальному часі!

---

## Запуск на ПК (Windows/Mac/Linux)

### 1. Встанови Python
- Завантаж з https://python.org (версія 3.9+)

### 2. Встанови залежності
```bash
cd nova
pip install -r requirements.txt
```

### 3. Запусти сервер
```bash
python app.py
```

### 4. Відкрий у браузері
```
http://localhost:5000
```

---

## Запуск на Android (Termux)

### 1. Встанови Termux з F-Droid (не з Google Play!)

### 2. В Termux:
```bash
pkg update && pkg upgrade
pkg install python
pip install flask flask-socketio flask-cors python-socketio
```

### 3. Скопіюй папку nova/ в телефон, потім:
```bash
cd /sdcard/nova   (або де зберіг)
python app.py
```

### 4. Відкрий у Chrome:
```
http://localhost:5000
```

### Щоб інші люди могли підключитись до тебе:
- Знайди свій IP: `ip addr` або `ifconfig`
- Вони відкривають: `http://ТВІЙip:5000`
- Всі мають бути в одній WiFi мережі

---

## Деплой в інтернет (безкоштовно)

### Варіант 1: Railway.app
1. Зареєструйся на railway.app
2. Завантаж папку nova/
3. Натисни Deploy
4. Отримаєш посилання типу: https://nova-xxx.railway.app

### Варіант 2: Render.com
1. Зареєструйся на render.com
2. New → Web Service
3. Підключи GitHub репозиторій
4. Build command: `pip install -r requirements.txt`
5. Start command: `python app.py`

---

## Структура проєкту
```
nova/
├── app.py          ← Flask сервер + API + WebSocket
├── requirements.txt ← Залежності Python
├── nova.db         ← База даних SQLite (створюється автоматично)
└── static/
    ├── index.html  ← Весь фронтенд
    └── uploads/    ← Завантажені фото (створюється автоматично)
```

## Що вміє:
✅ Реєстрація / Вхід
✅ Публікація постів з фото
✅ Лайки в реальному часі (WebSocket)
✅ Коментарі в реальному часі
✅ Чат між різними користувачами
✅ Профіль з редагуванням
✅ Підписки / підписники
✅ Збереження постів
✅ Пошук користувачів
✅ Сторіс (з постів)
✅ Мобільний дизайн як в Інсті
