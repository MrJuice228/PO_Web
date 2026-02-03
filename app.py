from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from datetime import datetime, timedelta
import sqlite3
import os
from functools import wraps
import json
import html

app = Flask(__name__)
app.secret_key = 'your-secret-key-here-change-in-production'
app.permanent_session_lifetime = timedelta(hours=24)

# Добавляем пользовательский фильтр для escapejs
@app.template_filter('escapejs')
def escapejs_filter(s):
    """Экранирование строк для JavaScript"""
    if s is None:
        return ''
    s = str(s)
    # Экранируем специальные символы JavaScript
    s = s.replace('\\', '\\\\')
    s = s.replace("'", "\\'")
    s = s.replace('"', '\\"')
    s = s.replace('\n', '\\n')
    s = s.replace('\r', '\\r')
    s = s.replace('\t', '\\t')
    return s

# Инициализация базы данных
def init_db():
    with sqlite3.connect('library.db') as conn:
        cursor = conn.cursor()
        
        # Таблица пользователей
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                is_admin BOOLEAN DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Таблица книг
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                author TEXT NOT NULL,
                year INTEGER,
                description TEXT,
                available BOOLEAN DEFAULT TRUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Таблица займов
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS borrows (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                book_id INTEGER NOT NULL,
                borrow_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                return_date TIMESTAMP,
                returned BOOLEAN DEFAULT FALSE,
                FOREIGN KEY (user_id) REFERENCES users (id),
                FOREIGN KEY (book_id) REFERENCES books (id)
            )
        ''')
        
        # Таблица лайков
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS likes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                book_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, book_id),
                FOREIGN KEY (user_id) REFERENCES users (id),
                FOREIGN KEY (book_id) REFERENCES books (id)
            )
        ''')
        
        # Таблица отзывов
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                book_id INTEGER NOT NULL,
                rating INTEGER CHECK(rating >= 1 AND rating <= 5),
                comment TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id),
                FOREIGN KEY (book_id) REFERENCES books (id)
            )
        ''')
        
        # Создаем тестового администратора, если его нет
        cursor.execute("SELECT * FROM users WHERE username = 'admin'")
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO users (username, password, is_admin) VALUES (?, ?, ?)",
                ('admin', 'admin123', 1)
            )
        
        # Создаем тестового пользователя
        cursor.execute("SELECT * FROM users WHERE username = 'user'")
        if not cursor.fetchone():
            cursor.execute(
                "INSERT INTO users (username, password, is_admin) VALUES (?, ?, ?)",
                ('user', 'user123', 0)
            )
        
        # Создаем книги из серии "Гарри Поттер" и "Властелин колец"
        cursor.execute("SELECT COUNT(*) FROM books")
        if cursor.fetchone()[0] == 0:
            test_books = [
                # Гарри Поттер
                ('Гарри Поттер и философский камень', 'Дж. К. Роулинг', 1997, 'Первая книга о юном волшебнике Гарри Поттере, который узнает, что он волшебник и отправляется в школу Хогвартс.', 1),
                ('Гарри Поттер и Тайная комната', 'Дж. К. Роулинг', 1998, 'Вторая книга о приключениях Гарри Поттера в Хогвартсе, где он расследует таинственные нападения на учеников.', 1),
                ('Гарри Поттер и узник Азкабана', 'Дж. К. Роулинг', 1999, 'Третья книга, в которой Гарри сталкивается с опасным беглецом из тюрьмы Азкабан.', 0),
                ('Гарри Поттер и Кубок огня', 'Дж. К. Роулинг', 2000, 'Четвертая книга, где Гарри участвует в Турнире Трех Волшебников.', 1),
                ('Гарри Поттер и Орден Феникса', 'Дж. К. Роулинг', 2003, 'Пятая книга, в которой Гарри создает отряд для обучения защите от темных искусств.', 1),
                ('Гарри Поттер и Принц-полукровка', 'Дж. К. Роулинг', 2005, 'Шестая книга, раскрывающая прошлое Волан-де-Морта.', 0),
                ('Гарри Поттер и Дары Смерти', 'Дж. К. Роулинг', 2007, 'Финальная книга, в которой Гарри ищет крестражи Волан-де-Морта.', 1),
                
                # Властелин колец
                ('Властелин Колец: Братство Кольца', 'Дж. Р. Р. Толкин', 1954, 'Первая часть эпопеи о Средиземье, где хоббит Фродо получает опасное Кольцо Всевластья.', 1),
                ('Властелин Колец: Две крепости', 'Дж. Р. Р. Толкин', 1954, 'Вторая часть, где члены Братства разделяются и продолжают свои опасные пути.', 1),
                ('Властелин Колец: Возвращение короля', 'Дж. Р. Р. Толкин', 1955, 'Завершающая часть трилогии о финальной битве за Средиземье.', 0),
                
                # Хоббит
                ('Хоббит, или Туда и обратно', 'Дж. Р. Р. Толкин', 1937, 'Приквел к "Властелину Колец" о приключениях хоббита Бильбо Бэггинса.', 1),
                
                # Сильмариллион
                ('Сильмариллион', 'Дж. Р. Р. Толкин', 1977, 'Мифологическая история Средиземья от его сотворения до Третьей Эпохи.', 1)
            ]
            cursor.executemany(
                "INSERT INTO books (title, author, year, description, available) VALUES (?, ?, ?, ?, ?)",
                test_books
            )
        
        conn.commit()

# Декоратор для проверки авторизации
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# Декоратор для проверки прав администратора
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if not session.get('is_admin'):
            flash('Доступ только для администраторов', 'error')
            return redirect(url_for('books_list'))
        return f(*args, **kwargs)
    return decorated_function

# Получение соединения с БД
def get_db():
    conn = sqlite3.connect('library.db')
    conn.row_factory = sqlite3.Row
    return conn

# Главная страница
@app.route('/')
def home():
    conn = get_db()
    cursor = conn.cursor()
    
    # Получаем статистику
    cursor.execute("SELECT COUNT(*) FROM books")
    total_books = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM reviews")
    total_reviews = cursor.fetchone()[0]
    
    conn.close()
    
    return render_template('index.html', 
                         total_books=total_books,
                         total_users=total_users,
                         total_reviews=total_reviews)

# Страница входа
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE username = ? AND password = ?", 
                      (username, password))
        user = cursor.fetchone()
        conn.close()
        
        if user:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['is_admin'] = bool(user['is_admin'])
            session.permanent = True
            
            flash('Вход выполнен успешно!', 'success')
            return redirect(url_for('books_list'))
        else:
            flash('Неверный логин или пароль', 'error')
            return redirect(url_for('login'))
    
    return render_template('login.html')

# Регистрация
@app.route('/register', methods=['POST'])
def register():
    username = request.form['username']
    password = request.form['password']
    
    if len(username) < 3 or len(username) > 20:
        flash('Логин должен быть от 3 до 20 символов', 'error')
        return redirect(url_for('login'))
    
    if len(password) < 6:
        flash('Пароль должен содержать минимум 6 символов', 'error')
        return redirect(url_for('login'))
    
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute("INSERT INTO users (username, password) VALUES (?, ?)", 
                      (username, password))
        conn.commit()
        
        # Автоматический вход после регистрации
        session['user_id'] = cursor.lastrowid
        session['username'] = username
        session['is_admin'] = False
        session.permanent = True
        
        flash('Регистрация успешна! Добро пожаловать!', 'success')
        return redirect(url_for('books_list'))
    except sqlite3.IntegrityError:
        flash('Пользователь с таким логином уже существует', 'error')
        return redirect(url_for('login'))
    finally:
        conn.close()

# Выход
@app.route('/logout')
def logout():
    session.clear()
    flash('Вы успешно вышли из системы', 'success')
    return redirect(url_for('home'))

# Список всех книг
@app.route('/books')
@login_required
def books_list():
    search = request.args.get('search', '')
    
    conn = get_db()
    cursor = conn.cursor()
    
    if search:
        cursor.execute("""
            SELECT b.*, 
                   (SELECT COUNT(*) FROM likes WHERE book_id = b.id) as likes_count,
                   (SELECT COUNT(*) FROM reviews WHERE book_id = b.id) as reviews_count,
                   (SELECT COUNT(*) FROM likes WHERE book_id = b.id AND user_id = ?) as liked
            FROM books b
            WHERE LOWER(b.title) LIKE ? OR LOWER(b.author) LIKE ? OR LOWER(b.description) LIKE ?
            ORDER BY b.title
        """, (session['user_id'], f'%{search.lower()}%', f'%{search.lower()}%', f'%{search.lower()}%'))
    else:
        cursor.execute("""
            SELECT b.*, 
                   (SELECT COUNT(*) FROM likes WHERE book_id = b.id) as likes_count,
                   (SELECT COUNT(*) FROM reviews WHERE book_id = b.id) as reviews_count,
                   (SELECT COUNT(*) FROM likes WHERE book_id = b.id AND user_id = ?) as liked
            FROM books b
            ORDER BY b.title
        """, (session['user_id'],))
    
    books = cursor.fetchall()
    
    # Получаем статистику
    cursor.execute("SELECT COUNT(*) FROM books")
    total_books = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM books WHERE available = 1")
    available_books = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM books WHERE available = 0")
    borrowed_books = cursor.fetchone()[0]
    
    conn.close()
    
    return render_template('books.html',
                         books=books,
                         search=search,
                         total_books=total_books,
                         available_books=available_books,
                         borrowed_books=borrowed_books)

# Детальная страница книги
@app.route('/book/<int:book_id>')
@login_required
def book_detail(book_id):
    conn = get_db()
    cursor = conn.cursor()
    
    # Получаем книгу
    cursor.execute("""
        SELECT b.*, 
               (SELECT COUNT(*) FROM likes WHERE book_id = b.id) as likes_count,
               (SELECT COUNT(*) FROM reviews WHERE book_id = b.id) as reviews_count,
               (SELECT COUNT(*) FROM likes WHERE book_id = b.id AND user_id = ?) as liked
        FROM books b
        WHERE b.id = ?
    """, (session['user_id'], book_id))
    
    book = cursor.fetchone()
    
    if not book:
        conn.close()
        flash('Книга не найдена', 'error')
        return redirect(url_for('books_list'))
    
    # Получаем отзывы
    cursor.execute("""
        SELECT r.*, u.username 
        FROM reviews r 
        JOIN users u ON r.user_id = u.id 
        WHERE r.book_id = ? 
        ORDER BY r.created_at DESC
    """, (book_id,))
    
    reviews = cursor.fetchall()
    
    # Получаем информацию о займе для текущего пользователя
    cursor.execute("""
        SELECT * FROM borrows 
        WHERE book_id = ? AND user_id = ? AND returned = 0
        ORDER BY borrow_date DESC 
        LIMIT 1
    """, (book_id, session['user_id']))
    
    current_borrow = cursor.fetchone()
    
    conn.close()
    
    return render_template('book_detail.html',
                         book=book,
                         reviews=reviews,
                         current_borrow=current_borrow)

# Лайк книги
@app.route('/like/<int:book_id>', methods=['POST'])
@login_required
def like_book(book_id):
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        # Проверяем, есть ли уже лайк
        cursor.execute("SELECT * FROM likes WHERE user_id = ? AND book_id = ?", 
                      (session['user_id'], book_id))
        
        if cursor.fetchone():
            # Убираем лайк
            cursor.execute("DELETE FROM likes WHERE user_id = ? AND book_id = ?", 
                          (session['user_id'], book_id))
            liked = False
        else:
            # Добавляем лайк
            cursor.execute("INSERT INTO likes (user_id, book_id) VALUES (?, ?)", 
                          (session['user_id'], book_id))
            liked = True
        
        # Получаем новое количество лайков
        cursor.execute("SELECT COUNT(*) FROM likes WHERE book_id = ?", (book_id,))
        likes_count = cursor.fetchone()[0]
        
        conn.commit()
        
        return jsonify({
            'success': True,
            'liked': liked,
            'count': likes_count
        })
    except Exception as e:
        conn.rollback()
        return jsonify({'success': False, 'error': str(e)})
    finally:
        conn.close()

# Мои книги
@app.route('/my_books')
@login_required
def my_books():
    conn = get_db()
    cursor = conn.cursor()
    
    # Получаем взятые книги
    cursor.execute("""
        SELECT b.*, br.borrow_date, br.return_date, br.returned,
               julianday('now') - julianday(br.borrow_date) as days_ago,
               CASE 
                   WHEN br.returned = 0 AND julianday('now') - julianday(br.borrow_date) > 30 
                   THEN julianday('now') - julianday(br.borrow_date) - 30
                   ELSE 0
               END as days_overdue
        FROM borrows br
        JOIN books b ON br.book_id = b.id
        WHERE br.user_id = ?
        ORDER BY br.borrow_date DESC
    """, (session['user_id'],))
    
    borrowed_books = cursor.fetchall()
    
    # Преобразуем в список словарей, чтобы можно было добавлять поля
    borrowed_books_list = []
    for book in borrowed_books:
        book_dict = dict(book)
        borrowed_books_list.append(book_dict)
    
    # Получаем понравившиеся книги
    cursor.execute("""
        SELECT b.* 
        FROM likes l
        JOIN books b ON l.book_id = b.id
        WHERE l.user_id = ?
        ORDER BY l.created_at DESC
    """, (session['user_id'],))
    
    liked_books = cursor.fetchall()
    
    # Статистика
    active_borrows = sum(1 for book in borrowed_books_list if not book['returned'])
    
    cursor.execute("SELECT COUNT(*) FROM reviews WHERE user_id = ?", (session['user_id'],))
    reviews_count = cursor.fetchone()[0]
    
    # Примерные данные для прогресса чтения
    books_read_this_month = len([b for b in borrowed_books_list if b['returned']])
    reading_goal = 5  # Цель: 5 книг в месяц
    reading_progress = min(100, int((books_read_this_month / reading_goal) * 100)) if books_read_this_month > 0 else 0
    
    conn.close()
    
    return render_template('my_books.html',
                         borrowed_books=borrowed_books_list,
                         liked_books=liked_books,
                         active_borrows=active_borrows,
                         reviews_count=reviews_count,
                         reading_progress=reading_progress,
                         books_read_this_month=books_read_this_month,
                         reading_goal=reading_goal)

# Админ-панель (ИСПРАВЛЕННАЯ ВЕРСИЯ)
@app.route('/admin')
@login_required
@admin_required
def admin_panel():
    conn = get_db()
    cursor = conn.cursor()
    
    # Получаем все книги
    cursor.execute("SELECT * FROM books ORDER BY title")
    books = cursor.fetchall()
    
    # Получаем всех пользователей
    cursor.execute("SELECT * FROM users ORDER BY username")
    users = cursor.fetchall()
    
    # Получаем активные займы
    cursor.execute("""
        SELECT br.*, u.username as user, b.title as book, b.author,
               br.borrow_date
        FROM borrows br
        JOIN users u ON br.user_id = u.id
        JOIN books b ON br.book_id = b.id
        WHERE br.returned = 0
        ORDER BY br.borrow_date DESC
    """)
    
    borrowed = cursor.fetchall()
    
    # Рассчитываем дни для каждого займа
    now = datetime.now()
    borrowed_list = []  # Создаем новый список для измененных данных
    
    for item in borrowed:
        # Преобразуем sqlite3.Row в словарь
        item_dict = dict(item)
        
        borrow_date = datetime.strptime(item_dict['borrow_date'], '%Y-%m-%d %H:%M:%S') if isinstance(item_dict['borrow_date'], str) else item_dict['borrow_date']
        days_ago = (now - borrow_date).days
        item_dict['days_ago'] = days_ago
        
        borrowed_list.append(item_dict)  # Добавляем в новый список
    
    conn.close()
    
    return render_template('admin.html',
                         books=books,
                         users=users,
                         borrowed=borrowed_list,  # Используем измененный список
                         now=now)

# Добавить книгу (админ)
@app.route('/admin/add_book', methods=['POST'])
@login_required
@admin_required
def admin_add_book():
    title = request.form.get('title', '')
    author = request.form.get('author', '')
    year = request.form.get('year', '') if request.form.get('year') else None
    description = request.form.get('description', '')
    
    if not title or not author:
        flash('Название и автор обязательны для заполнения', 'error')
        return redirect(url_for('admin_panel'))
    
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            INSERT INTO books (title, author, year, description, available)
            VALUES (?, ?, ?, ?, 1)
        """, (title, author, year, description))
        
        conn.commit()
        flash(f'Книга "{title}" успешно добавлена!', 'success')
    except Exception as e:
        conn.rollback()
        flash(f'Ошибка при добавлении книги: {str(e)}', 'error')
    finally:
        conn.close()
    
    return redirect(url_for('admin_panel'))

# Удалить книгу (админ)
@app.route('/admin/delete_book/<int:book_id>')
@login_required
@admin_required
def admin_delete_book(book_id):
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute("SELECT title FROM books WHERE id = ?", (book_id,))
        book = cursor.fetchone()
        
        if book:
            cursor.execute("DELETE FROM books WHERE id = ?", (book_id,))
            conn.commit()
            flash(f'Книга "{book["title"]}" удалена!', 'success')
        else:
            flash('Книга не найдена', 'error')
    except Exception as e:
        conn.rollback()
        flash(f'Ошибка при удалении книги: {str(e)}', 'error')
    finally:
        conn.close()
    
    return redirect(url_for('admin_panel'))

# Вернуть книгу (админ)
@app.route('/admin/return_book/<int:book_id>')
@login_required
@admin_required
def admin_return_book(book_id):
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            UPDATE borrows 
            SET returned = 1, return_date = CURRENT_TIMESTAMP 
            WHERE book_id = ? AND returned = 0
        """, (book_id,))
        
        cursor.execute("UPDATE books SET available = 1 WHERE id = ?", (book_id,))
        
        conn.commit()
        flash('Книга отмечена как возвращенная', 'success')
    except Exception as e:
        conn.rollback()
        flash(f'Ошибка при возврате книги: {str(e)}', 'error')
    finally:
        conn.close()
    
    return redirect(url_for('admin_panel'))

# Выдать книгу (админ)
@app.route('/admin/borrow_book', methods=['POST'])
@login_required
@admin_required
def admin_borrow_book():
    book_id = request.form.get('book_id')
    user_id = request.form.get('user_id')
    
    if not book_id or not user_id:
        flash('Выберите книгу и пользователя', 'error')
        return redirect(url_for('admin_panel'))
    
    conn = get_db()
    cursor = conn.cursor()
    
    try:
        # Проверяем доступность книги
        cursor.execute("SELECT available, title FROM books WHERE id = ?", (book_id,))
        book = cursor.fetchone()
        
        if not book:
            flash('Книга не найдена', 'error')
            return redirect(url_for('admin_panel'))
        
        if not book['available']:
            flash('Книга уже выдана', 'error')
            return redirect(url_for('admin_panel'))
        
        # Проверяем пользователя
        cursor.execute("SELECT username FROM users WHERE id = ?", (user_id,))
        user = cursor.fetchone()
        
        if not user:
            flash('Пользователь не найден', 'error')
            return redirect(url_for('admin_panel'))
        
        # Создаем запись о займе
        cursor.execute("""
            INSERT INTO borrows (user_id, book_id, borrow_date, returned)
            VALUES (?, ?, CURRENT_TIMESTAMP, 0)
        """, (user_id, book_id))
        
        # Помечаем книгу как недоступную
        cursor.execute("UPDATE books SET available = 0 WHERE id = ?", (book_id,))
        
        conn.commit()
        flash(f'Книга "{book["title"]}" выдана пользователю {user["username"]}', 'success')
    except Exception as e:
        conn.rollback()
        flash(f'Ошибка при выдаче книги: {str(e)}', 'error')
    finally:
        conn.close()
    
    return redirect(url_for('admin_panel'))

# Добавить отзыв
@app.route('/review/<int:book_id>', methods=['POST'])
@login_required
def add_review(book_id):
    try:
        rating = int(request.form.get('rating', 0))
        comment = request.form.get('comment', '').strip()
        
        if rating < 1 or rating > 5:
            flash('Оценка должна быть от 1 до 5', 'error')
            return redirect(url_for('book_detail', book_id=book_id))
        
        if not comment:
            flash('Отзыв не может быть пустым', 'error')
            return redirect(url_for('book_detail', book_id=book_id))
        
        conn = get_db()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO reviews (user_id, book_id, rating, comment)
            VALUES (?, ?, ?, ?)
        """, (session['user_id'], book_id, rating, comment))
        
        conn.commit()
        flash('Отзыв успешно добавлен!', 'success')
    except Exception as e:
        flash(f'Ошибка при добавлении отзыва: {str(e)}', 'error')
    finally:
        conn.close()
    
    return redirect(url_for('book_detail', book_id=book_id))

# Запуск приложения
if __name__ == '__main__':
    # Создаем папку для шаблонов, если её нет
    if not os.path.exists('templates'):
        os.makedirs('templates')
        print('Папка templates создана')
    
    # Исправляем файл admin.html чтобы удалить фильтр escapejs
    if os.path.exists('admin.txt'):
        try:
            with open('admin.txt', 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Заменяем все вызовы фильтра escapejs
            content = content.replace("|escapejs", "")
            
            with open('templates/admin.html', 'w', encoding='utf-8') as f:
                f.write(content)
            print('Файл admin.html создан (исправлен фильтр escapejs)')
        except Exception as e:
            print(f'Ошибка при обработке admin.txt: {e}')
    
    # Остальные файлы просто копируем
    html_files = {
        'index.txt': 'index.html',
        'login.txt': 'login.html',
        'books.txt': 'books.html',
        'my_books.txt': 'my_books.html'
    }
    
    for source, target in html_files.items():
        if os.path.exists(source):
            try:
                with open(source, 'r', encoding='utf-8') as f:
                    content = f.read()
                with open(f'templates/{target}', 'w', encoding='utf-8') as f:
                    f.write(content)
                print(f'Файл {target} создан в папке templates')
            except Exception as e:
                print(f'Ошибка при копировании {source}: {e}')
    
    # Создаем шаблон детальной страницы книги
    book_detail_template = '''<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ book.title }} - Библиотечная система</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            color: #333;
        }
        
        .container {
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
        }
        
        .header {
            background: rgba(255, 255, 255, 0.95);
            border-radius: 15px;
            padding: 25px 30px;
            margin-bottom: 25px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 20px;
        }
        
        .header-left h1 {
            color: #2c3e50;
            font-size: 2em;
            margin-bottom: 5px;
        }
        
        .header-left p {
            color: #7f8c8d;
        }
        
        .nav {
            display: flex;
            gap: 10px;
            margin-bottom: 25px;
            flex-wrap: wrap;
        }
        
        .nav-btn {
            padding: 12px 25px;
            background: white;
            border: none;
            border-radius: 8px;
            text-decoration: none;
            color: #333;
            font-weight: 500;
            transition: all 0.3s ease;
            display: flex;
            align-items: center;
            gap: 8px;
            cursor: pointer;
        }
        
        .nav-btn:hover {
            background: #667eea;
            color: white;
            transform: translateY(-2px);
        }
        
        .book-detail {
            background: white;
            border-radius: 15px;
            padding: 30px;
            margin-bottom: 30px;
            box-shadow: 0 10px 30px rgba(0, 0, 0, 0.1);
        }
        
        .book-header {
            display: flex;
            gap: 30px;
            margin-bottom: 30px;
            flex-wrap: wrap;
        }
        
        .book-cover {
            flex: 0 0 200px;
            height: 300px;
            background: linear-gradient(45deg, #667eea, #764ba2);
            border-radius: 10px;
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-size: 4em;
        }
        
        .book-info {
            flex: 1;
        }
        
        .book-title {
            font-size: 2.2em;
            color: #2c3e50;
            margin-bottom: 10px;
        }
        
        .book-author {
            font-size: 1.3em;
            color: #667eea;
            margin-bottom: 20px;
            font-weight: 600;
        }
        
        .book-meta {
            display: flex;
            gap: 20px;
            margin-bottom: 20px;
            color: #666;
        }
        
        .book-description {
            line-height: 1.6;
            margin-bottom: 25px;
            font-size: 1.1em;
        }
        
        .book-status {
            display: inline-block;
            padding: 10px 20px;
            border-radius: 25px;
            font-weight: 600;
            margin-bottom: 20px;
        }
        
        .available {
            background: #e8f5e9;
            color: #28a745;
        }
        
        .unavailable {
            background: #ffebee;
            color: #dc3545;
        }
        
        .actions {
            display: flex;
            gap: 15px;
            flex-wrap: wrap;
        }
        
        .btn {
            padding: 12px 25px;
            border: none;
            border-radius: 8px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s ease;
            display: flex;
            align-items: center;
            gap: 8px;
        }
        
        .btn-primary {
            background: #667eea;
            color: white;
        }
        
        .btn-primary:hover {
            background: #5a6fd8;
            transform: translateY(-2px);
        }
        
        .btn-secondary {
            background: #f8f9fa;
            color: #333;
            border: 1px solid #ddd;
        }
        
        .btn-secondary:hover {
            background: #e9ecef;
        }
        
        .reviews-section {
            background: white;
            border-radius: 15px;
            padding: 30px;
            margin-bottom: 30px;
        }
        
        .reviews-title {
            font-size: 1.8em;
            color: #2c3e50;
            margin-bottom: 20px;
            padding-bottom: 10px;
            border-bottom: 2px solid #f0f0f0;
        }
        
        .review-form {
            background: #f8f9fa;
            padding: 20px;
            border-radius: 10px;
            margin-bottom: 30px;
        }
        
        .form-group {
            margin-bottom: 15px;
        }
        
        .form-group label {
            display: block;
            margin-bottom: 5px;
            color: #333;
            font-weight: 500;
        }
        
        .form-group select,
        .form-group textarea {
            width: 100%;
            padding: 10px;
            border: 2px solid #e0e0e0;
            border-radius: 6px;
            font-family: inherit;
        }
        
        .review-item {
            border-bottom: 1px solid #eee;
            padding: 20px 0;
        }
        
        .review-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 10px;
        }
        
        .review-author {
            font-weight: 600;
            color: #2c3e50;
        }
        
        .review-rating {
            color: #ffc107;
            font-weight: 600;
        }
        
        .review-date {
            color: #7f8c8d;
            font-size: 0.9em;
        }
        
        .review-text {
            line-height: 1.5;
            color: #555;
        }
        
        .no-reviews {
            text-align: center;
            padding: 40px 20px;
            color: #7f8c8d;
        }
        
        .flash-messages {
            margin-bottom: 20px;
        }
        
        .flash-message {
            padding: 15px;
            border-radius: 8px;
            margin-bottom: 10px;
            font-weight: 500;
        }
        
        .flash-success {
            background: #d4edda;
            color: #155724;
            border: 1px solid #c3e6cb;
        }
        
        .flash-error {
            background: #f8d7da;
            color: #721c24;
            border: 1px solid #f5c6cb;
        }
        
        @media (max-width: 768px) {
            .book-header {
                flex-direction: column;
            }
            
            .book-cover {
                width: 100%;
                max-width: 200px;
                margin: 0 auto;
            }
            
            .actions {
                flex-direction: column;
            }
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div class="header-left">
                <h1>📚 Библиотечная система</h1>
                <p>Детальная информация о книге</p>
            </div>
            <div style="display: flex; gap: 15px; align-items: center;">
                <div style="background: #f8f9fa; padding: 10px 15px; border-radius: 8px;">
                    <strong>{{ session.username }}</strong>
                    <br>
                    <small>{{ "Администратор" if session.is_admin else "Читатель" }}</small>
                </div>
                <a href="{{ url_for('logout') }}" class="nav-btn" style="background: #dc3545; color: white;">🚪 Выйти</a>
            </div>
        </div>
        
        <div class="nav">
            <a href="{{ url_for('books_list') }}" class="nav-btn">📚 Все книги</a>
            <a href="{{ url_for('my_books') }}" class="nav-btn">❤️ Мои книги</a>
            {% if session.is_admin %}
            <a href="{{ url_for('admin_panel') }}" class="nav-btn">⚙️ Админ-панель</a>
            {% endif %}
            <a href="{{ url_for('home') }}" class="nav-btn">🏠 Главная</a>
        </div>
        
        <div class="flash-messages">
            {% with messages = get_flashed_messages(with_categories=true) %}
                {% if messages %}
                    {% for category, message in messages %}
                        <div class="flash-message flash-{{ category }}">{{ message }}</div>
                    {% endfor %}
                {% endif %}
            {% endwith %}
        </div>
        
        <div class="book-detail">
            <div class="book-header">
                <div class="book-cover">
                    📚
                </div>
                <div class="book-info">
                    <h1 class="book-title">{{ book.title }}</h1>
                    <div class="book-author">✍️ {{ book.author }}</div>
                    
                    <div class="book-meta">
                        <div>📅 <strong>Год издания:</strong> {{ book.year or "Не указан" }}</div>
                        <div>❤️ <strong>Лайков:</strong> {{ book.likes_count or 0 }}</div>
                        <div>💬 <strong>Отзывов:</strong> {{ book.reviews_count or 0 }}</div>
                    </div>
                    
                    <div class="book-description">
                        {{ book.description or "Описание отсутствует." }}
                    </div>
                    
                    <div class="book-status {% if book.available %}available{% else %}unavailable{% endif %}">
                        {% if book.available %}
                            ✓ В наличии
                        {% else %}
                            ✗ Нет в наличии
                        {% endif %}
                    </div>
                    
                    <div class="actions">
                        {% if book.available %}
                            {% if session.is_admin %}
                            <button class="btn btn-primary" onclick="borrowBook()">
                                📤 Выдать книгу
                            </button>
                            {% else %}
                            <button class="btn btn-primary" onclick="requestBorrow()">
                                📖 Запросить книгу
                            </button>
                            {% endif %}
                        {% else %}
                            {% if current_borrow and current_borrow.returned == 0 %}
                            <div style="background: #e3f2fd; padding: 10px 15px; border-radius: 8px;">
                                ⏳ Книга у вас на руках
                            </div>
                            {% else %}
                            <button class="btn btn-secondary" onclick="subscribeToBook()">
                                🔔 Уведомить о появлении
                            </button>
                            {% endif %}
                        {% endif %}
                        
                        <button class="btn btn-secondary" onclick="likeBook()" id="like-btn">
                            {% if book.liked %}❤️{% else %}🤍{% endif %} 
                            <span id="like-text">{% if book.liked %}Лайкнут{% else %}Лайк{% endif %}</span>
                        </button>
                    </div>
                </div>
            </div>
        </div>
        
        <div class="reviews-section">
            <h2 class="reviews-title">💬 Отзывы о книге</h2>
            
            <div class="review-form">
                <h3 style="margin-bottom: 15px;">Добавить отзыв</h3>
                <form method="POST" action="{{ url_for('add_review', book_id=book.id) }}">
                    <div class="form-group">
                        <label for="rating">Ваша оценка:</label>
                        <select id="rating" name="rating" required>
                            <option value="">Выберите оценку</option>
                            <option value="5">5 ★ - Отлично</option>
                            <option value="4">4 ★ - Хорошо</option>
                            <option value="3">3 ★ - Удовлетворительно</option>
                            <option value="2">2 ★ - Плохо</option>
                            <option value="1">1 ★ - Ужасно</option>
                        </select>
                    </div>
                    
                    <div class="form-group">
                        <label for="comment">Ваш отзыв:</label>
                        <textarea id="comment" name="comment" rows="4" placeholder="Напишите ваш отзыв здесь..." required></textarea>
                    </div>
                    
                    <button type="submit" class="btn btn-primary">📝 Опубликовать отзыв</button>
                </form>
            </div>
            
            {% if reviews %}
                {% for review in reviews %}
                <div class="review-item">
                    <div class="review-header">
                        <div class="review-author">{{ review.username }}</div>
                        <div class="review-rating">{{ '★' * review.rating }}{{ '☆' * (5 - review.rating) }}</div>
                    </div>
                    <div class="review-date">{{ review.created_at[:10] if review.created_at else "" }}</div>
                    <div class="review-text">{{ review.comment }}</div>
                </div>
                {% endfor %}
            {% else %}
                <div class="no-reviews">
                    📝 Пока нет отзывов. Будьте первым!
                </div>
            {% endif %}
        </div>
    </div>
    
    <script>
        async function likeBook() {
            const response = await fetch(`/like/{{ book.id }}`, {
                method: 'POST',
                headers: {'Content-Type': 'application/json'}
            });
            
            if (response.ok) {
                const data = await response.json();
                const btn = document.getElementById('like-btn');
                const text = document.getElementById('like-text');
                
                if (data.liked) {
                    btn.innerHTML = '❤️ <span id="like-text">Лайкнут</span>';
                    btn.style.background = '#dc3545';
                    btn.style.color = 'white';
                } else {
                    btn.innerHTML = '🤍 <span id="like-text">Лайк</span>';
                    btn.style.background = '';
                    btn.style.color = '';
                }
                
                // Обновляем счетчик лайков
                const likeCount = document.querySelector('.book-meta div:nth-child(2)');
                if (likeCount) {
                    likeCount.innerHTML = `❤️ <strong>Лайков:</strong> ${data.count}`;
                }
            }
        }
        
        function requestBorrow() {
            if (confirm('Запросить книгу для займа?')) {
                alert('Запрос отправлен администратору. Ожидайте подтверждения.');
            }
        }
        
        function subscribeToBook() {
            if (confirm('Получать уведомление, когда книга станет доступной?')) {
                alert('Вы подписаны на уведомление!');
            }
        }
        
        function borrowBook() {
            window.location.href = '{{ url_for("admin_panel") }}#loans-tab';
        }
    </script>
</body>
</html>'''
    
    # Сохраняем шаблон детальной страницы
    try:
        with open('templates/book_detail.html', 'w', encoding='utf-8') as f:
            f.write(book_detail_template)
        print('Файл book_detail.html создан в папке templates')
    except Exception as e:
        print(f'Ошибка при создании book_detail.html: {e}')
    
    # Инициализируем базу данных
    try:
        init_db()
        print('База данных инициализирована')
    except Exception as e:
        print(f'Ошибка при инициализации БД: {e}')
    
    # Запускаем приложение
    print('\n=== Запуск библиотечной системы ===')
    print('Откройте в браузере: http://localhost:5000')
    print('Тестовые учетные данные:')
    print('- Администратор: логин "admin", пароль "admin123"')
    print('- Пользователь: логин "user", пароль "user123"')
    print('===================================\n')
    
    app.run(debug=True, port=5000)