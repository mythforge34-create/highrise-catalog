from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory
from database import get_db, init_db, ensure_columns
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv
import cloudinary
import cloudinary.uploader
import os
import re

load_dotenv()

ADMIN_USERNAMES = ['Star_Weaver', 'I_STAR', 'Iskalatorva', 'MofiMaff']

app = Flask(__name__)
app.secret_key = 'highrise_catalog_secret_key_2024'
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024

cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET")
)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def upload_to_cloudinary(file, folder):
    result = cloudinary.uploader.upload(file, folder=folder, resource_type='image')
    return result['secure_url']

def delete_image(value):
    if not value:
        return
    if value.startswith('http'):
        m = re.search(r'/image/upload/v\d+/([^?]+)', value)
        if m:
            public_id = m.group(1)
            public_id = re.sub(r'\.[a-zA-Z0-9]+$', '', public_id)
            cloudinary.uploader.destroy(public_id)
    else:
        filepath = os.path.join('uploads', value)
        if os.path.exists(filepath):
            os.remove(filepath)

init_db()
ensure_columns()

def make_admins():
    if not ADMIN_USERNAMES:
        return
    db = get_db()
    for nick in ADMIN_USERNAMES:
        db.execute('UPDATE users SET is_admin=1 WHERE username=?', (nick,))
    db.commit()
    db.close()

make_admins()

def get_current_user():
    if 'user_id' not in session:
        return None
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    db.close()
    return user

def is_admin(user):
    if not user:
        return False
    return user['username'] in ADMIN_USERNAMES or user['is_admin'] == 1

def get_theme_color(user):
    if user and user['theme_color']:
        return user['theme_color']
    return '#a855f7'

def get_user_badges(db, user_id):
    rows = db.execute('SELECT badge_type FROM user_badges WHERE user_id = ?', (user_id,)).fetchall()
    return [r['badge_type'] for r in rows]

@app.route('/')
def home():
    db = get_db()
    categories = request.args.getlist('category')
    color = request.args.get('color', '')
    for_threads = request.args.get('for_threads', '')
    search = request.args.get('search', '')
    sort = request.args.get('sort', 'new')

    user = get_current_user()
    items = []

    if sort == 'following' and user:
        following_ids = db.execute(
            'SELECT following_id FROM subscriptions WHERE follower_id = ?', (user['id'],)
        ).fetchall()
        if following_ids:
            ids = [f['following_id'] for f in following_ids]
            placeholders = ','.join(['?' for _ in ids])
            query = f'''
                SELECT items.*, users.username as author_name, users.theme_color as author_color
                FROM items JOIN users ON items.user_id = users.id
                WHERE items.user_id IN ({placeholders})
            '''
            params = ids
            if categories:
                ph = ','.join(['?' for _ in categories])
                query += f' AND items.category IN ({ph})'
                params.extend(categories)
            if color:
                query += ' AND items.color = ?'
                params.append(color)
            if for_threads:
                query += ' AND items.for_threads = 1'
            if search:
                query += ' AND (items.title LIKE ? OR items.description LIKE ? OR items.hashtags LIKE ?)'
                params.extend([f'%{search}%', f'%{search}%', f'%{search}%'])
            query += ' ORDER BY items.created_at DESC'
            items = db.execute(query, params).fetchall()
    else:
        query = '''
            SELECT items.*, users.username as author_name, users.theme_color as author_color
            FROM items JOIN users ON items.user_id = users.id WHERE 1=1
        '''
        params = []
        if categories:
            ph = ','.join(['?' for _ in categories])
            query += f' AND items.category IN ({ph})'
            params.extend(categories)
        if color:
            query += ' AND items.color = ?'
            params.append(color)
        if for_threads:
            query += ' AND items.for_threads = 1'
        if search:
            query += ' AND (items.title LIKE ? OR items.description LIKE ? OR items.hashtags LIKE ?)'
            params.extend([f'%{search}%', f'%{search}%', f'%{search}%'])
        if sort == 'popular' or sort == 'likes':
            query += ' ORDER BY items.likes DESC'
        else:
            query += ' ORDER BY items.created_at DESC'
        items = db.execute(query, params).fetchall()

    db.close()
    return render_template('index.html', user=user, items=items,
                           selected_categories=categories, selected_color=color,
                           selected_for_threads=for_threads,
                           search_query=search, selected_sort=sort,
                           admin_mode=is_admin(user), user_theme_color=get_theme_color(user))

@app.route('/rules')
def rules():
    return render_template('rules.html')

@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory('uploads', filename)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        password_confirm = request.form.get('password_confirm', '')

        if len(password) < 6:
            flash('Пароль должен быть минимум 6 символов.', 'error')
            return render_template('register.html')
        if password != password_confirm:
            flash('Пароли не совпадают.', 'error')
            return render_template('register.html')

        hashed_password = generate_password_hash(password)
        try:
            db = get_db()
            db.execute('INSERT INTO users (username, password) VALUES (?, ?)', (username, hashed_password))
            db.commit(); db.close()
            flash('Регистрация успешна! Теперь войди.', 'success')
            return redirect(url_for('login'))
        except Exception:
            flash('Пользователь с таким именем уже существует.', 'error')
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        db = get_db()
        user = db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
        db.close()
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            flash('Вход выполнен!', 'success')
            return redirect(url_for('home'))
        else:
            flash('Неверное имя или пароль.', 'error')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Ты вышла из аккаунта.', 'success')
    return redirect(url_for('home'))

@app.route('/profile')
def profile():
    user = get_current_user()
    if not user:
        flash('Сначала войди в аккаунт.', 'error')
        return redirect(url_for('login'))
    db = get_db()
    my_items = db.execute('SELECT * FROM items WHERE user_id = ? ORDER BY pinned DESC, created_at DESC', (user['id'],)).fetchall()
    favorites = db.execute('''
        SELECT items.* FROM items JOIN favorites ON items.id = favorites.item_id
        WHERE favorites.user_id = ? ORDER BY favorites.created_at DESC
    ''', (user['id'],)).fetchall()
    badges = get_user_badges(db, user['id'])
    db.close()
    return render_template('profile.html', user=user, my_items=my_items,
                           favorites=favorites, admin_mode=is_admin(user),
                           user_theme_color=get_theme_color(user), badges=badges)

@app.route('/update_profile', methods=['POST'])
def update_profile():
    user = get_current_user()
    if not user:
        return redirect(url_for('login'))

    name = request.form.get('name', '')
    highrise_nick = request.form.get('highrise_nick', '')
    bio = request.form.get('bio', '')
    contact_type = request.form.get('contact_type', '')
    contact_value = request.form.get('contact_value', '')
    contact_visible = 1 if request.form.get('contact_visible') else 0
    theme_color = request.form.get('theme_color', '#a855f7')

    avatar_filename = user['avatar']
    if 'avatar' in request.files:
        file = request.files['avatar']
        if file and file.filename != '':
            if allowed_file(file.filename):
                new_avatar = upload_to_cloudinary(file, 'highrise/avatars')
                delete_image(user['avatar'])
                avatar_filename = new_avatar
            else:
                flash('Аватарка должна быть картинкой.', 'error')
                return redirect(url_for('profile'))

    banner_filename = user['banner']
    if 'banner' in request.files:
        file = request.files['banner']
        if file and file.filename != '':
            if allowed_file(file.filename):
                new_banner = upload_to_cloudinary(file, 'highrise/banners')
                delete_image(user['banner'])
                banner_filename = new_banner
            else:
                flash('Баннер должен быть картинкой.', 'error')
                return redirect(url_for('profile'))

    db = get_db()
    db.execute('''UPDATE users SET name=?, highrise_nick=?, bio=?, contact_type=?,
        contact_value=?, contact_visible=?, theme_color=?, avatar=?, banner=? WHERE id=?''',
        (name, highrise_nick, bio, contact_type, contact_value, contact_visible,
         theme_color, avatar_filename, banner_filename, user['id']))
    db.commit(); db.close()
    flash('Профиль обновлён!', 'success')
    return redirect(url_for('profile'))

@app.route('/add_item', methods=['GET', 'POST'])
def add_item():
    user = get_current_user()
    if not user:
        flash('Сначала войди в аккаунт.', 'error')
        return redirect(url_for('login'))

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        category = request.form.get('category', '').strip()
        color = request.form.get('color', '').strip()
        hashtags = request.form.get('hashtags', '').strip()
        price = request.form.get('price', '').strip()
        for_threads = 1 if request.form.get('for_threads') else 0

        if not title:
            flash('Введи название предмета.', 'error')
            return redirect(url_for('add_item'))
        if not category:
            flash('Выбери категорию.', 'error')
            return redirect(url_for('add_item'))
        if not color:
            flash('Выбери цвет.', 'error')
            return redirect(url_for('add_item'))

        file = request.files.get('image')
        if not file or file.filename == '':
            flash('Прикрепи фотографию.', 'error')
            return redirect(url_for('add_item'))
        if not allowed_file(file.filename):
            flash('Неверный формат.', 'error')
            return redirect(url_for('add_item'))

        image_url = upload_to_cloudinary(file, 'highrise/items')

        db = get_db()
        db.execute('''INSERT INTO items (user_id, title, description, category, color, hashtags, image, price, for_threads)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)''',
            (user['id'], title, description, category, color, hashtags, image_url, price, for_threads))
        db.commit(); db.close()
        flash('Предмет опубликован!', 'success')
        return redirect(url_for('home'))

    return render_template('add_item.html', user=user, admin_mode=is_admin(user),
                           user_theme_color=get_theme_color(user))

@app.route('/edit_item/<int:item_id>', methods=['GET', 'POST'])
def edit_item(item_id):
    user = get_current_user()
    if not user:
        flash('Сначала войди.', 'error')
        return redirect(url_for('login'))

    db = get_db()
    item = db.execute('SELECT * FROM items WHERE id = ?', (item_id,)).fetchone()

    if not item:
        flash('Предмет не найден.', 'error')
        db.close()
        return redirect(url_for('home'))

    if item['user_id'] != user['id'] and not is_admin(user):
        flash('Редактировать может только автор или админ.', 'error')
        db.close()
        return redirect(url_for('home'))

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        description = request.form.get('description', '').strip()
        category = request.form.get('category', '').strip()
        color = request.form.get('color', '').strip()
        hashtags = request.form.get('hashtags', '').strip()
        price = request.form.get('price', '').strip()
        for_threads = 1 if request.form.get('for_threads') else 0

        if not title:
            flash('Введи название.', 'error')
            db.close()
            return redirect(url_for('edit_item', item_id=item_id))

        new_image_url = item['image']
        file = request.files.get('image')
        if file and file.filename != '':
            if allowed_file(file.filename):
                new_image_url = upload_to_cloudinary(file, 'highrise/items')
                delete_image(item['image'])
            else:
                flash('Неверный формат фото.', 'error')
                db.close()
                return redirect(url_for('edit_item', item_id=item_id))

        db.execute('''UPDATE items SET title=?, description=?, category=?, color=?,
            hashtags=?, image=?, price=?, for_threads=? WHERE id=?''',
            (title, description, category, color, hashtags, new_image_url, price, for_threads, item_id))
        db.commit(); db.close()
        flash('Предмет обновлён!', 'success')
        return redirect(url_for('view_item', item_id=item_id))

    db.close()
    return render_template('edit_item.html', item=item, user=user,
                           admin_mode=is_admin(user),
                           user_theme_color=get_theme_color(user))

@app.route('/item/<int:item_id>')
def view_item(item_id):
    db = get_db()
    db.execute('UPDATE items SET views = views + 1 WHERE id = ?', (item_id,))
    db.commit()
    item = db.execute('''SELECT items.*, users.username as author_name, users.theme_color as author_color,
        users.avatar as author_avatar, users.highrise_nick as author_highrise
        FROM items JOIN users ON items.user_id = users.id WHERE items.id = ?''', (item_id,)).fetchone()
    if not item:
        flash('Предмет не найден.', 'error')
        return redirect(url_for('home'))

    user = get_current_user()
    is_favorite = False
    if user:
        fav = db.execute('SELECT id FROM favorites WHERE user_id = ? AND item_id = ?', (user['id'], item_id)).fetchone()
        is_favorite = fav is not None
    db.close()
    return render_template('item.html', item=item, user=user,
                           is_favorite=is_favorite, admin_mode=is_admin(user),
                           user_theme_color=get_theme_color(user))

@app.route('/user/<username>')
def view_user(username):
    db = get_db()
    profile_user = db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
    if not profile_user:
        flash('Пользователь не найден.', 'error')
        return redirect(url_for('home'))
    items = db.execute('SELECT * FROM items WHERE user_id = ? ORDER BY pinned DESC, created_at DESC', (profile_user['id'],)).fetchall()
    badges = get_user_badges(db, profile_user['id'])
    is_following = False
    current_user = get_current_user()
    if current_user and current_user['id'] != profile_user['id']:
        sub = db.execute('SELECT id FROM subscriptions WHERE follower_id = ? AND following_id = ?',
                         (current_user['id'], profile_user['id'])).fetchone()
        is_following = sub is not None
    followers_count = db.execute('SELECT COUNT(*) as cnt FROM subscriptions WHERE following_id = ?', (profile_user['id'],)).fetchone()['cnt']
    following_count = db.execute('SELECT COUNT(*) as cnt FROM subscriptions WHERE follower_id = ?', (profile_user['id'],)).fetchone()['cnt']
    db.close()
    return render_template('user_profile.html', profile_user=profile_user, items=items,
                           user=current_user, admin_mode=is_admin(current_user),
                           user_theme_color=get_theme_color(profile_user),
                           badges=badges, is_following=is_following,
                           followers_count=followers_count, following_count=following_count)

@app.route('/subscribe/<username>')
def subscribe(username):
    user = get_current_user()
    if not user:
        flash('Сначала войди.', 'error')
        return redirect(url_for('login'))
    db = get_db()
    target = db.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
    if target and target['id'] != user['id']:
        try:
            db.execute('INSERT INTO subscriptions (follower_id, following_id) VALUES (?, ?)', (user['id'], target['id']))
            db.commit()
            flash(f'Ты подписалась на @{username}!', 'success')
        except Exception:
            flash('Ты уже подписана.', 'error')
    db.close()
    return redirect(url_for('view_user', username=username))

@app.route('/unsubscribe/<username>')
def unsubscribe(username):
    user = get_current_user()
    if not user:
        return redirect(url_for('login'))
    db = get_db()
    target = db.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
    if target:
        db.execute('DELETE FROM subscriptions WHERE follower_id = ? AND following_id = ?', (user['id'], target['id']))
        db.commit()
        flash(f'Ты отписалась от @{username}.', 'success')
    db.close()
    return redirect(url_for('view_user', username=username))

@app.route('/toggle_favorite/<int:item_id>')
def toggle_favorite(item_id):
    user = get_current_user()
    if not user:
        flash('Сначала войди.', 'error')
        return redirect(url_for('login'))
    db = get_db()
    existing = db.execute('SELECT id FROM favorites WHERE user_id = ? AND item_id = ?', (user['id'], item_id)).fetchone()
    if existing:
        db.execute('DELETE FROM favorites WHERE user_id = ? AND item_id = ?', (user['id'], item_id))
        db.execute('UPDATE items SET likes = MAX(0, likes - 1) WHERE id = ?', (item_id,))
        flash('Удалено из избранного.', 'success')
    else:
        db.execute('INSERT INTO favorites (user_id, item_id) VALUES (?, ?)', (user['id'], item_id))
        db.execute('UPDATE items SET likes = likes + 1 WHERE id = ?', (item_id,))
        flash('Добавлено в избранное! ❤️', 'success')
    db.commit(); db.close()
    return redirect(url_for('view_item', item_id=item_id))

@app.route('/pin_item/<int:item_id>')
def pin_item(item_id):
    user = get_current_user()
    if not user:
        flash('Сначала войди.', 'error')
        return redirect(url_for('home'))
    db = get_db()
    item = db.execute('SELECT * FROM items WHERE id = ?', (item_id,)).fetchone()
    if not item or item['user_id'] != user['id']:
        flash('Закрепить можно только свой предмет.', 'error')
        db.close()
        return redirect(url_for('home'))
    db.execute('UPDATE items SET pinned = 1 WHERE id = ?', (item_id,))
    db.commit(); db.close()
    flash('Предмет закреплён 📌', 'success')
    return redirect(request.referrer or url_for('home'))

@app.route('/unpin_item/<int:item_id>')
def unpin_item(item_id):
    user = get_current_user()
    if not user:
        flash('Сначала войди.', 'error')
        return redirect(url_for('home'))
    db = get_db()
    item = db.execute('SELECT * FROM items WHERE id = ?', (item_id,)).fetchone()
    if not item or item['user_id'] != user['id']:
        flash('Открепить можно только свой предмет.', 'error')
        db.close()
        return redirect(url_for('home'))
    db.execute('UPDATE items SET pinned = 0 WHERE id = ?', (item_id,))
    db.commit(); db.close()
    flash('Предмет откреплён.', 'success')
    return redirect(request.referrer or url_for('home'))

@app.route('/report_item/<int:item_id>', methods=['POST'])
def report_item(item_id):
    user = get_current_user()
    if not user:
        flash('Сначала войди.', 'error')
        return redirect(url_for('login'))
    reason = request.form.get('reason', '')
    db = get_db()
    db.execute('INSERT INTO reports (reporter_id, item_id, report_type, reason) VALUES (?, ?, ?, ?)',
               (user['id'], item_id, 'item', reason))
    db.commit(); db.close()
    flash('Жалоба отправлена.', 'success')
    return redirect(url_for('view_item', item_id=item_id))

@app.route('/report_user/<username>', methods=['POST'])
def report_user(username):
    user = get_current_user()
    if not user:
        flash('Сначала войди.', 'error')
        return redirect(url_for('login'))
    reason = request.form.get('reason', '')
    db = get_db()
    reported = db.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
    if reported:
        db.execute('INSERT INTO reports (reporter_id, user_id, report_type, reason) VALUES (?, ?, ?, ?)',
                   (user['id'], reported['id'], 'user', reason))
        db.commit()
    db.close()
    flash('Жалоба отправлена.', 'success')
    return redirect(url_for('view_user', username=username))

@app.route('/delete_item/<int:item_id>')
def delete_item(item_id):
    user = get_current_user()
    if not user:
        flash('Сначала войди.', 'error')
        return redirect(url_for('login'))
    db = get_db()
    item = db.execute('SELECT * FROM items WHERE id = ?', (item_id,)).fetchone()
    if not item:
        flash('Предмет не найден.', 'error')
        return redirect(url_for('home'))
    if item['user_id'] != user['id'] and not is_admin(user):
        flash('Удалить может только автор или админ.', 'error')
        return redirect(url_for('home'))
    delete_image(item['image'])
    db.execute('DELETE FROM items WHERE id = ?', (item_id,))
    db.execute('DELETE FROM favorites WHERE item_id = ?', (item_id,))
    db.commit(); db.close()
    flash('Объявление удалено.', 'success')
    return redirect(url_for('home'))

@app.route('/admin')
def admin():
    user = get_current_user()
    if not user or not is_admin(user):
        flash('Доступ запрещён.', 'error')
        return redirect(url_for('home'))
    db = get_db()
    reports = db.execute('''SELECT reports.*, users.username as reporter_name,
        items.title as item_title, items.image as item_image,
        reported_user.username as reported_username
        FROM reports LEFT JOIN users ON reports.reporter_id = users.id
        LEFT JOIN items ON reports.item_id = items.id
        LEFT JOIN users as reported_user ON reports.user_id = reported_user.id
        ORDER BY reports.created_at DESC''').fetchall()
    db.close()
    return render_template('admin.html', user=user, reports=reports, admin_mode=True,
                           user_theme_color=get_theme_color(user))

@app.route('/admin/delete_item/<int:item_id>', methods=['POST'])
def admin_delete_item(item_id):
    user = get_current_user()
    if not user or not is_admin(user):
        flash('Доступ запрещён.', 'error')
        return redirect(url_for('home'))
    reason = request.form.get('reason', '')
    db = get_db()
    item = db.execute('SELECT image FROM items WHERE id = ?', (item_id,)).fetchone()
    if item:
        delete_image(item['image'])
    db.execute('DELETE FROM items WHERE id = ?', (item_id,))
    db.execute('DELETE FROM favorites WHERE item_id = ?', (item_id,))
    db.commit(); db.close()
    flash(f'Предмет удалён. Причина: {reason or "не указана"}', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/delete_user/<int:user_id>', methods=['POST'])
def admin_delete_user(user_id):
    user = get_current_user()
    if not user or not is_admin(user):
        flash('Доступ запрещён.', 'error')
        return redirect(url_for('home'))
    reason = request.form.get('reason', '')
    db = get_db()
    target = db.execute('SELECT avatar, banner FROM users WHERE id = ?', (user_id,)).fetchone()
    if target:
        delete_image(target['avatar'])
        delete_image(target['banner'])
    db.execute('DELETE FROM users WHERE id = ?', (user_id,))
    db.execute('DELETE FROM items WHERE user_id = ?', (user_id,))
    db.commit(); db.close()
    flash(f'Пользователь удалён. Причина: {reason or "не указана"}', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/delete_report/<int:report_id>')
def admin_delete_report(report_id):
    user = get_current_user()
    if not user or not is_admin(user):
        flash('Доступ запрещён.', 'error')
        return redirect(url_for('home'))
    db = get_db()
    db.execute('DELETE FROM reports WHERE id = ?', (report_id,))
    db.commit(); db.close()
    flash('Жалоба удалена.', 'success')
    return redirect(url_for('admin'))

@app.route('/admin/remove_avatar/<int:user_id>', methods=['POST'])
def admin_remove_avatar(user_id):
    user = get_current_user()
    if not user or not is_admin(user):
        flash('Доступ запрещён.', 'error')
        return redirect(url_for('home'))
    reason = request.form.get('reason', '')
    db = get_db()
    target = db.execute('SELECT avatar FROM users WHERE id = ?', (user_id,)).fetchone()
    if target:
        delete_image(target['avatar'])
        db.execute('UPDATE users SET avatar = ? WHERE id = ?', ('', user_id))
        db.commit()
        flash(f'Аватарка удалена. Причина: {reason or "не указана"}', 'success')
    db.close()
    return redirect(request.referrer or url_for('home'))

@app.route('/admin/remove_banner/<int:user_id>', methods=['POST'])
def admin_remove_banner(user_id):
    user = get_current_user()
    if not user or not is_admin(user):
        flash('Доступ запрещён.', 'error')
        return redirect(url_for('home'))
    reason = request.form.get('reason', '')
    db = get_db()
    target = db.execute('SELECT banner FROM users WHERE id = ?', (user_id,)).fetchone()
    if target:
        delete_image(target['banner'])
        db.execute('UPDATE users SET banner = ? WHERE id = ?', ('', user_id))
        db.commit()
        flash(f'Баннер удалён. Причина: {reason or "не указана"}', 'success')
    db.close()
    return redirect(request.referrer or url_for('home'))

@app.route('/admin/add_badge/<username>/<badge_type>')
def admin_add_badge(username, badge_type):
    user = get_current_user()
    if not user or not is_admin(user):
        flash('Доступ запрещён.', 'error')
        return redirect(url_for('home'))
    if badge_type not in ('fast', 'organizer', 'blogger'):
        flash('Неверный тип бейджа.', 'error')
        return redirect(url_for('view_user', username=username))
    db = get_db()
    target = db.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
    if target:
        try:
            db.execute('INSERT INTO user_badges (user_id, badge_type) VALUES (?, ?)', (target['id'], badge_type))
            db.commit()
            flash(f'Бейдж добавлен @{username}.', 'success')
        except Exception:
            flash('Бейдж уже есть.', 'error')
    db.close()
    return redirect(url_for('view_user', username=username))

@app.route('/admin/remove_badge/<username>/<badge_type>')
def admin_remove_badge(username, badge_type):
    user = get_current_user()
    if not user or not is_admin(user):
        flash('Доступ запрещён.', 'error')
        return redirect(url_for('home'))
    db = get_db()
    target = db.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
    if target:
        db.execute('DELETE FROM user_badges WHERE user_id = ? AND badge_type = ?', (target['id'], badge_type))
        db.commit()
        flash(f'Бейдж удалён у @{username}.', 'success')
    db.close()
    return redirect(url_for('view_user', username=username))

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)