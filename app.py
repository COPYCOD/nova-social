from flask import Flask, request, jsonify, send_from_directory, session
from flask_socketio import SocketIO, emit, join_room, leave_room
from flask_cors import CORS
import sqlite3, os, hashlib, uuid, time, base64
from functools import wraps
from datetime import datetime

app = Flask(__name__, static_folder='static')
app.secret_key = os.environ.get('SECRET_KEY', os.urandom(24).hex())
CORS(app, supports_credentials=True)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# На Render/Railway використовуємо /data для постійного зберігання
DATA_DIR = os.environ.get('DATA_DIR', '.')
DB_PATH = os.path.join(DATA_DIR, 'nova.db')
UPLOAD_FOLDER = os.path.join(DATA_DIR, 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ── DATABASE SETUP ──────────────────────────────────────────
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as db:
        db.executescript('''
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                avatar TEXT DEFAULT '',
                bio TEXT DEFAULT '',
                link TEXT DEFAULT '',
                created_at INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS follows (
                follower_id TEXT,
                following_id TEXT,
                created_at INTEGER DEFAULT 0,
                PRIMARY KEY (follower_id, following_id)
            );
            CREATE TABLE IF NOT EXISTS posts (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                caption TEXT DEFAULT '',
                image TEXT DEFAULT '',
                created_at INTEGER DEFAULT 0,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS likes (
                user_id TEXT,
                post_id TEXT,
                created_at INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, post_id)
            );
            CREATE TABLE IF NOT EXISTS comments (
                id TEXT PRIMARY KEY,
                post_id TEXT NOT NULL,
                user_id TEXT NOT NULL,
                text TEXT NOT NULL,
                created_at INTEGER DEFAULT 0,
                FOREIGN KEY (post_id) REFERENCES posts(id),
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                from_id TEXT NOT NULL,
                to_id TEXT NOT NULL,
                text TEXT NOT NULL,
                read INTEGER DEFAULT 0,
                created_at INTEGER DEFAULT 0,
                FOREIGN KEY (from_id) REFERENCES users(id),
                FOREIGN KEY (to_id) REFERENCES users(id)
            );
            CREATE TABLE IF NOT EXISTS stories (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                image TEXT NOT NULL,
                created_at INTEGER DEFAULT 0,
                expires_at INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS saved_posts (
                user_id TEXT,
                post_id TEXT,
                created_at INTEGER DEFAULT 0,
                PRIMARY KEY (user_id, post_id)
            );
        ''')
    print("✅ База даних готова")

init_db()

# ── HELPERS ─────────────────────────────────────────────────
def hash_pw(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def new_id():
    return str(uuid.uuid4())[:12]

def ts():
    return int(time.time() * 1000)

def time_ago(ms):
    s = (ts() - ms) // 1000
    if s < 60: return 'щойно'
    if s < 3600: return f'{s//60} хв. тому'
    if s < 86400: return f'{s//3600} год. тому'
    if s < 604800: return f'{s//86400} дн. тому'
    return datetime.fromtimestamp(ms/1000).strftime('%d.%m.%Y')

def require_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Не авторизований'}), 401
        return f(*args, **kwargs)
    return decorated

def user_dict(row, me_id=None):
    if not row: return None
    d = dict(row)
    d.pop('password', None)
    with get_db() as db:
        d['followers_count'] = db.execute('SELECT COUNT(*) FROM follows WHERE following_id=?', (d['id'],)).fetchone()[0]
        d['following_count'] = db.execute('SELECT COUNT(*) FROM follows WHERE follower_id=?', (d['id'],)).fetchone()[0]
        d['posts_count'] = db.execute('SELECT COUNT(*) FROM posts WHERE user_id=?', (d['id'],)).fetchone()[0]
        if me_id:
            d['is_following'] = bool(db.execute('SELECT 1 FROM follows WHERE follower_id=? AND following_id=?', (me_id, d['id'])).fetchone())
    return d

def post_dict(row, me_id=None):
    if not row: return None
    d = dict(row)
    with get_db() as db:
        author = db.execute('SELECT * FROM users WHERE id=?', (d['user_id'],)).fetchone()
        d['author'] = user_dict(author)
        d['likes_count'] = db.execute('SELECT COUNT(*) FROM likes WHERE post_id=?', (d['id'],)).fetchone()[0]
        d['comments_count'] = db.execute('SELECT COUNT(*) FROM comments WHERE post_id=?', (d['id'],)).fetchone()[0]
        if me_id:
            d['is_liked'] = bool(db.execute('SELECT 1 FROM likes WHERE user_id=? AND post_id=?', (me_id, d['id'])).fetchone())
            d['is_saved'] = bool(db.execute('SELECT 1 FROM saved_posts WHERE user_id=? AND post_id=?', (me_id, d['id'])).fetchone())
        d['time_ago'] = time_ago(d['created_at'])
    return d

# ── AUTH ROUTES ──────────────────────────────────────────────
@app.route('/api/auth/register', methods=['POST'])
def register():
    data = request.json
    name = data.get('name','').strip()
    username = data.get('username','').strip().lower()
    email = data.get('email','').strip().lower()
    password = data.get('password','')
    if not all([name, username, email, password]):
        return jsonify({'error': 'Заповніть всі поля'}), 400
    if len(password) < 6:
        return jsonify({'error': 'Пароль мінімум 6 символів'}), 400
    with get_db() as db:
        if db.execute('SELECT 1 FROM users WHERE username=?', (username,)).fetchone():
            return jsonify({'error': "Ім'я вже зайнято"}), 400
        if db.execute('SELECT 1 FROM users WHERE email=?', (email,)).fetchone():
            return jsonify({'error': 'Email вже зареєстровано'}), 400
        uid = new_id()
        avatar = f'https://i.pravatar.cc/150?u={uid}'
        db.execute('INSERT INTO users VALUES (?,?,?,?,?,?,?,?,?)',
            (uid, username, name, email, hash_pw(password), avatar, '', '', ts()))
    session['user_id'] = uid
    with get_db() as db:
        user = db.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
    return jsonify({'user': user_dict(user)})

@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.json
    login_val = data.get('login','').strip()
    password = data.get('password','')
    with get_db() as db:
        user = db.execute('SELECT * FROM users WHERE (username=? OR email=?) AND password=?',
            (login_val, login_val, hash_pw(password))).fetchone()
    if not user:
        return jsonify({'error': 'Невірний логін або пароль'}), 401
    session['user_id'] = user['id']
    return jsonify({'user': user_dict(user)})

@app.route('/api/auth/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'ok': True})

@app.route('/api/auth/me')
def me():
    if 'user_id' not in session:
        return jsonify({'user': None})
    with get_db() as db:
        user = db.execute('SELECT * FROM users WHERE id=?', (session['user_id'],)).fetchone()
    return jsonify({'user': user_dict(user, session['user_id'])})

# ── USER ROUTES ──────────────────────────────────────────────
@app.route('/api/users/<uid>')
@require_auth
def get_user(uid):
    me_id = session['user_id']
    with get_db() as db:
        user = db.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
    if not user:
        return jsonify({'error': 'Не знайдено'}), 404
    return jsonify({'user': user_dict(user, me_id)})

@app.route('/api/users/search')
@require_auth
def search_users():
    q = request.args.get('q','').strip()
    me_id = session['user_id']
    with get_db() as db:
        rows = db.execute("SELECT * FROM users WHERE (username LIKE ? OR name LIKE ?) AND id!=? LIMIT 20",
            (f'%{q}%', f'%{q}%', me_id)).fetchall()
    return jsonify({'users': [user_dict(r, me_id) for r in rows]})

@app.route('/api/users/<uid>/edit', methods=['PUT'])
@require_auth
def edit_user(uid):
    if session['user_id'] != uid:
        return jsonify({'error': 'Доступ заборонено'}), 403
    data = request.json
    name = data.get('name','').strip()
    username = data.get('username','').strip().lower()
    bio = data.get('bio','').strip()
    link = data.get('link','').strip()
    if not name or not username:
        return jsonify({'error': "Ім'я не може бути порожнім"}), 400
    with get_db() as db:
        conflict = db.execute('SELECT 1 FROM users WHERE username=? AND id!=?', (username, uid)).fetchone()
        if conflict:
            return jsonify({'error': "Ім'я вже зайнято"}), 400
        # handle avatar upload
        avatar_url = None
        if data.get('avatar_data'):
            try:
                img_data = data['avatar_data'].split(',')[1]
                filename = f'avatar_{uid}.jpg'
                filepath = os.path.join(UPLOAD_FOLDER, filename)
                with open(filepath, 'wb') as f:
                    f.write(base64.b64decode(img_data))
                avatar_url = f'/static/uploads/{filename}'
            except: pass
        if avatar_url:
            db.execute('UPDATE users SET name=?,username=?,bio=?,link=?,avatar=? WHERE id=?',
                (name, username, bio, link, avatar_url, uid))
        else:
            db.execute('UPDATE users SET name=?,username=?,bio=?,link=? WHERE id=?',
                (name, username, bio, link, uid))
        user = db.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
    return jsonify({'user': user_dict(user)})

@app.route('/api/users/<uid>/follow', methods=['POST'])
@require_auth
def toggle_follow(uid):
    me_id = session['user_id']
    if me_id == uid:
        return jsonify({'error': 'Не можна підписатись на себе'}), 400
    with get_db() as db:
        existing = db.execute('SELECT 1 FROM follows WHERE follower_id=? AND following_id=?', (me_id, uid)).fetchone()
        if existing:
            db.execute('DELETE FROM follows WHERE follower_id=? AND following_id=?', (me_id, uid))
            following = False
        else:
            db.execute('INSERT INTO follows VALUES (?,?,?)', (me_id, uid, ts()))
            following = True
        count = db.execute('SELECT COUNT(*) FROM follows WHERE following_id=?', (uid,)).fetchone()[0]
    return jsonify({'following': following, 'followers_count': count})

# ── POST ROUTES ──────────────────────────────────────────────
@app.route('/api/posts/feed')
@require_auth
def feed():
    me_id = session['user_id']
    with get_db() as db:
        rows = db.execute('''
            SELECT p.* FROM posts p
            WHERE p.user_id = ?
               OR p.user_id IN (SELECT following_id FROM follows WHERE follower_id=?)
            ORDER BY p.created_at DESC LIMIT 50
        ''', (me_id, me_id)).fetchall()
    return jsonify({'posts': [post_dict(r, me_id) for r in rows]})

@app.route('/api/posts/explore')
@require_auth
def explore():
    me_id = session['user_id']
    with get_db() as db:
        rows = db.execute('SELECT * FROM posts ORDER BY created_at DESC LIMIT 30').fetchall()
    return jsonify({'posts': [post_dict(r, me_id) for r in rows]})

@app.route('/api/posts', methods=['POST'])
@require_auth
def create_post():
    me_id = session['user_id']
    data = request.json
    caption = data.get('caption','').strip()
    image_url = ''
    if data.get('image_data'):
        try:
            img_data = data['image_data'].split(',')[1]
            pid = new_id()
            filename = f'post_{pid}.jpg'
            filepath = os.path.join(UPLOAD_FOLDER, filename)
            with open(filepath, 'wb') as f:
                f.write(base64.b64decode(img_data))
            image_url = f'/static/uploads/{filename}'
        except Exception as e:
            return jsonify({'error': f'Помилка фото: {e}'}), 400
    if not caption and not image_url:
        return jsonify({'error': 'Додай фото або текст'}), 400
    pid = new_id()
    with get_db() as db:
        db.execute('INSERT INTO posts VALUES (?,?,?,?,?)', (pid, me_id, caption, image_url, ts()))
        row = db.execute('SELECT * FROM posts WHERE id=?', (pid,)).fetchone()
    return jsonify({'post': post_dict(row, me_id)})

@app.route('/api/posts/<pid>', methods=['DELETE'])
@require_auth
def delete_post(pid):
    me_id = session['user_id']
    with get_db() as db:
        post = db.execute('SELECT * FROM posts WHERE id=?', (pid,)).fetchone()
        if not post:
            return jsonify({'error': 'Не знайдено'}), 404
        if post['user_id'] != me_id:
            return jsonify({'error': 'Доступ заборонено'}), 403
        db.execute('DELETE FROM posts WHERE id=?', (pid,))
        db.execute('DELETE FROM likes WHERE post_id=?', (pid,))
        db.execute('DELETE FROM comments WHERE post_id=?', (pid,))
    return jsonify({'ok': True})

@app.route('/api/posts/<pid>/like', methods=['POST'])
@require_auth
def toggle_like(pid):
    me_id = session['user_id']
    with get_db() as db:
        existing = db.execute('SELECT 1 FROM likes WHERE user_id=? AND post_id=?', (me_id, pid)).fetchone()
        if existing:
            db.execute('DELETE FROM likes WHERE user_id=? AND post_id=?', (me_id, pid))
            liked = False
        else:
            db.execute('INSERT INTO likes VALUES (?,?,?)', (me_id, pid, ts()))
            liked = True
        count = db.execute('SELECT COUNT(*) FROM likes WHERE post_id=?', (pid,)).fetchone()[0]
    socketio.emit('like_update', {'post_id': pid, 'likes_count': count}, room=f'post_{pid}')
    return jsonify({'liked': liked, 'likes_count': count})

@app.route('/api/posts/<pid>/save', methods=['POST'])
@require_auth
def toggle_save(pid):
    me_id = session['user_id']
    with get_db() as db:
        existing = db.execute('SELECT 1 FROM saved_posts WHERE user_id=? AND post_id=?', (me_id, pid)).fetchone()
        if existing:
            db.execute('DELETE FROM saved_posts WHERE user_id=? AND post_id=?', (me_id, pid))
            saved = False
        else:
            db.execute('INSERT INTO saved_posts VALUES (?,?,?)', (me_id, pid, ts()))
            saved = True
    return jsonify({'saved': saved})

@app.route('/api/posts/<pid>/comments')
@require_auth
def get_comments(pid):
    me_id = session['user_id']
    with get_db() as db:
        rows = db.execute('SELECT c.*, u.username, u.name, u.avatar FROM comments c JOIN users u ON c.user_id=u.id WHERE c.post_id=? ORDER BY c.created_at ASC', (pid,)).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d['time_ago'] = time_ago(d['created_at'])
        d['is_mine'] = d['user_id'] == me_id
        result.append(d)
    return jsonify({'comments': result})

@app.route('/api/posts/<pid>/comments', methods=['POST'])
@require_auth
def add_comment(pid):
    me_id = session['user_id']
    text = request.json.get('text','').strip()
    if not text:
        return jsonify({'error': 'Порожній коментар'}), 400
    cid = new_id()
    with get_db() as db:
        db.execute('INSERT INTO comments VALUES (?,?,?,?,?)', (cid, pid, me_id, text, ts()))
        row = db.execute('SELECT c.*, u.username, u.name, u.avatar FROM comments c JOIN users u ON c.user_id=u.id WHERE c.id=?', (cid,)).fetchone()
        count = db.execute('SELECT COUNT(*) FROM comments WHERE post_id=?', (pid,)).fetchone()[0]
    d = dict(row); d['time_ago'] = 'щойно'; d['is_mine'] = True
    socketio.emit('new_comment', {'post_id': pid, 'comment': d, 'count': count}, room=f'post_{pid}')
    return jsonify({'comment': d, 'count': count})

# ── MESSAGES ROUTES ──────────────────────────────────────────
@app.route('/api/messages/threads')
@require_auth
def get_threads():
    me_id = session['user_id']
    with get_db() as db:
        rows = db.execute('''
            SELECT DISTINCT
                CASE WHEN m.from_id=? THEN m.to_id ELSE m.from_id END as other_id
            FROM messages m
            WHERE m.from_id=? OR m.to_id=?
        ''', (me_id, me_id, me_id)).fetchall()
        threads = []
        for r in rows:
            other_id = r['other_id']
            user = db.execute('SELECT * FROM users WHERE id=?', (other_id,)).fetchone()
            last_msg = db.execute('''SELECT * FROM messages
                WHERE (from_id=? AND to_id=?) OR (from_id=? AND to_id=?)
                ORDER BY created_at DESC LIMIT 1''', (me_id, other_id, other_id, me_id)).fetchone()
            unread = db.execute('SELECT COUNT(*) FROM messages WHERE from_id=? AND to_id=? AND read=0', (other_id, me_id)).fetchone()[0]
            if user and last_msg:
                threads.append({
                    'user': user_dict(user, me_id),
                    'last_message': dict(last_msg),
                    'last_time_ago': time_ago(last_msg['created_at']),
                    'unread': unread
                })
    threads.sort(key=lambda x: x['last_message']['created_at'], reverse=True)
    return jsonify({'threads': threads})

@app.route('/api/messages/<uid>')
@require_auth
def get_messages(uid):
    me_id = session['user_id']
    with get_db() as db:
        rows = db.execute('''SELECT * FROM messages
            WHERE (from_id=? AND to_id=?) OR (from_id=? AND to_id=?)
            ORDER BY created_at ASC''', (me_id, uid, uid, me_id)).fetchall()
        db.execute('UPDATE messages SET read=1 WHERE from_id=? AND to_id=?', (uid, me_id))
    result = []
    for r in rows:
        d = dict(r)
        d['time_ago'] = time_ago(d['created_at'])
        d['is_mine'] = d['from_id'] == me_id
        result.append(d)
    return jsonify({'messages': result})

@app.route('/api/messages/<uid>', methods=['POST'])
@require_auth
def send_message(uid):
    me_id = session['user_id']
    text = request.json.get('text','').strip()
    if not text: return jsonify({'error': 'Порожнє повідомлення'}), 400
    mid = new_id()
    now = ts()
    with get_db() as db:
        db.execute('INSERT INTO messages VALUES (?,?,?,?,?,?)', (mid, me_id, uid, text, 0, now))
        sender = db.execute('SELECT * FROM users WHERE id=?', (me_id,)).fetchone()
    msg = {'id': mid, 'from_id': me_id, 'to_id': uid, 'text': text, 'read': 0, 'created_at': now, 'time_ago': 'щойно', 'is_mine': True}
    # emit to both users via socketio
    socketio.emit('new_message', {**msg, 'is_mine': False, 'sender': user_dict(sender)}, room=f'user_{uid}')
    socketio.emit('new_message', {**msg, 'is_mine': True}, room=f'user_{me_id}')
    return jsonify({'message': msg})

# ── USER POSTS ───────────────────────────────────────────────
@app.route('/api/users/<uid>/posts')
@require_auth
def user_posts(uid):
    me_id = session['user_id']
    with get_db() as db:
        rows = db.execute('SELECT * FROM posts WHERE user_id=? ORDER BY created_at DESC', (uid,)).fetchall()
    return jsonify({'posts': [post_dict(r, me_id) for r in rows]})

@app.route('/api/users/me/saved')
@require_auth
def saved_posts():
    me_id = session['user_id']
    with get_db() as db:
        rows = db.execute('''SELECT p.* FROM posts p
            JOIN saved_posts s ON p.id=s.post_id
            WHERE s.user_id=? ORDER BY s.created_at DESC''', (me_id,)).fetchall()
    return jsonify({'posts': [post_dict(r, me_id) for r in rows]})

# ── SOCKET.IO ────────────────────────────────────────────────
@socketio.on('join')
def on_join(data):
    user_id = data.get('user_id')
    if user_id:
        join_room(f'user_{user_id}')

@socketio.on('join_post')
def on_join_post(data):
    pid = data.get('post_id')
    if pid:
        join_room(f'post_{pid}')

@socketio.on('disconnect')
def on_disconnect():
    pass

# ── SERVE FRONTEND ───────────────────────────────────────────
@app.route('/')
def index():
    return send_from_directory('static', 'index.html')

@app.route('/static/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    is_dev = os.environ.get('FLASK_ENV') == 'development'
    print(f"🚀 Nova запущено → http://localhost:{port}")
    socketio.run(app, host='0.0.0.0', port=port, debug=is_dev, allow_unsafe_werkzeug=True)
