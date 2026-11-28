import socket
import threading
import json
import hashlib
import time
import os

PORT = 7777
DATA_DIR = os.environ.get("DATA_DIR", "/data")
USERS_FILE = os.path.join(DATA_DIR, "users.json")
MESSAGES_FILE = os.path.join(DATA_DIR, "messages.json")
NOTICES_FILE = os.path.join(DATA_DIR, "notices.json")

ROLES = ["админ", "сотрудник", "начальник", "гость"]
MAX_FAILS = 5
BLOCK_SECONDS = 300

users = {}
messages = {}
notices = []
lock = threading.Lock()
fails = {}


def hash_password(password):
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def save_users():
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(users, f, ensure_ascii=False, indent=2)


def save_messages():
    with open(MESSAGES_FILE, "w", encoding="utf-8") as f:
        json.dump(messages, f, ensure_ascii=False, indent=2)


def save_notices():
    with open(NOTICES_FILE, "w", encoding="utf-8") as f:
        json.dump(notices, f, ensure_ascii=False, indent=2)


def load_data():
    global users, messages, notices
    if not os.path.isdir(DATA_DIR):
        os.makedirs(DATA_DIR)
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, "r", encoding="utf-8") as f:
            users = json.load(f)
    if os.path.exists(MESSAGES_FILE):
        with open(MESSAGES_FILE, "r", encoding="utf-8") as f:
            messages = json.load(f)
    if os.path.exists(NOTICES_FILE):
        with open(NOTICES_FILE, "r", encoding="utf-8") as f:
            notices = json.load(f)
    if not users:
        users["админ"] = {
            "password": hash_password("1234"),
            "role": "админ",
            "requested_role": "админ",
            "phone": "",
            "emp_id": "",
            "approved": True
        }
        save_users()
        print("Создан аккаунт администратора. Логин: админ, пароль: 1234")


def send_text(wfile, text):
    wfile.write(text + "\n")
    wfile.flush()


def send_prompt(wfile, session):
    base = "сеть"
    screen = session["screen"]
    if screen == "main":
        wfile.write(base + "> ")
    elif screen == "login":
        wfile.write(base + "/вход> ")
    elif screen == "register":
        wfile.write(base + "/регистрация> ")
    elif screen == "edit":
        wfile.write(base + "/" + session["login"] + "/редактирование> ")
    elif screen == "compose":
        wfile.write(base + "/" + session["login"] + "/написание> ")
    else:
        wfile.write(base + "/" + session["login"] + "> ")
    wfile.flush()


def unread_count(login):
    n = 0
    for m in messages.get(login, []):
        if not m["read"]:
            n = n + 1
    return n


def print_inbox(wfile, login):
    box = messages.get(login, [])
    if len(box) == 0:
        send_text(wfile, "Сообщений нет.")
        return
    send_text(wfile, "Ваши сообщения:")
    for m in box:
        mark = " "
        if not m["read"]:
            mark = "*"
        send_text(wfile, mark + " [" + m["time"] + "] от " + m["from"] + ": " + m["text"])
        m["read"] = True
    save_messages()


def help_main(wfile):
    send_text(wfile, "Доступные команды:")
    send_text(wfile, "  вход — войти в сеть")
    send_text(wfile, "  регистрация — создать аккаунт")
    send_text(wfile, "  help — список команд")
    send_text(wfile, "  назад — закрыть соединение")


def help_user(wfile, session):
    send_text(wfile, "Доступные команды:")
    send_text(wfile, "  профиль — посмотреть свой профиль")
    send_text(wfile, "  редактировать — внести телефон и id сотрудника")
    send_text(wfile, "  написать <логин> — отправить сообщение")
    send_text(wfile, "  сообщения — прочитать входящие")
    send_text(wfile, "  назад — выйти из аккаунта")
    if users[session["login"]]["role"] == "админ":
        send_text(wfile, "  заявки — посмотреть новые аккаунты на проверку")
        send_text(wfile, "  подтвердить <логин> — выдать запрошенные права")


def do_login(wfile, session, line, ip):
    words = line.split()
    if len(words) != 2:
        send_text(wfile, "Ошибка формата. Нужно ровно два слова: логин и пароль, разделённые пробелом.")
        send_prompt(wfile, session)
        return
    login = words[0]
    password = words[1]
    with lock:
        now = time.time()
        f = fails.get(ip, {"count": 0, "until": 0})
        if now < f["until"]:
            left = int(f["until"] - now) + 1
            send_text(wfile, "Слишком много неудачных попыток с вашего адреса. Вход заблокирован ещё " + str(left) + " сек.")
            send_prompt(wfile, session)
            return
        if login not in users:
            f["count"] = f["count"] + 1
            if f["count"] >= MAX_FAILS:
                f["until"] = now + BLOCK_SECONDS
                f["count"] = 0
                send_text(wfile, "Такого аккаунта не найдено. Проверьте логин либо создайте аккаунт командой 'регистрация'.")
                send_text(wfile, "Слишком много неудачных попыток. Вход с вашего адреса заблокирован на 5 минут.")
            else:
                send_text(wfile, "Такого аккаунта не найдено. Проверьте логин либо создайте аккаунт командой 'регистрация'.")
        elif users[login]["password"] != hash_password(password):
            f["count"] = f["count"] + 1
            if f["count"] >= MAX_FAILS:
                f["until"] = now + BLOCK_SECONDS
                f["count"] = 0
                send_text(wfile, "Неверный пароль.")
                send_text(wfile, "Слишком много неудачных попыток. Вход с вашего адреса заблокирован на 5 минут.")
            else:
                send_text(wfile, "Неверный пароль.")
        else:
            fails.pop(ip, None)
            session["screen"] = "user"
            session["login"] = login
            send_text(wfile, "Вход выполнен. Добро пожаловать, " + login + "!")
            if users[login]["role"] == "гость" and not users[login]["approved"]:
                send_text(wfile, 'Вам временно выданы права "гость". Чтобы их проверили, отредактируйте профиль и внесите корпоративные данные.')
            n = unread_count(login)
            if n > 0:
                send_text(wfile, "У вас непрочитанных сообщений: " + str(n))
        fails[ip] = f
    send_prompt(wfile, session)


def do_register(wfile, session, line):
    words = line.split()
    if len(words) != 3:
        send_text(wfile, "Ошибка формата. Нужно ровно три слова: логин, пароль и запрашиваемые права.")
        send_prompt(wfile, session)
        return
    login = words[0]
    password = words[1]
    role = words[2]
    if role not in ROLES:
        send_text(wfile, "Права указаны неверно. Доступно: " + ", ".join(ROLES) + ".")
        send_prompt(wfile, session)
        return
    with lock:
        if login in users:
            send_text(wfile, "Такой аккаунт уже существует. Придумайте другой логин.")
            send_prompt(wfile, session)
            return
        users[login] = {
            "password": hash_password(password),
            "role": "гость",
            "requested_role": role,
            "phone": "",
            "emp_id": "",
            "approved": False
        }
        save_users()
        notices.append({"login": login, "requested_role": role, "filled": False})
        save_notices()
    send_text(wfile, 'Аккаунт успешно создан! Вам временно выданы права пользователя "гость" до проверки вашего аккаунта.')
    send_text(wfile, "Чтобы ваш аккаунт проверили, отредактируйте профиль, внеся ваши корпоративные данные: команда 'редактировать'.")
    session["screen"] = "user"
    session["login"] = login
    send_prompt(wfile, session)


def do_edit(wfile, session, line):
    words = line.split()
    if len(words) < 2:
        send_text(wfile, "Ошибка формата. Пример: телефон +79001234567 или id A-101")
        send_prompt(wfile, session)
        return
    field = words[0]
    value = " ".join(words[1:])
    login = session["login"]
    with lock:
        if field == "телефон":
            users[login]["phone"] = value
            send_text(wfile, "Телефон сохранён: " + value)
        elif field == "id":
            users[login]["emp_id"] = value
            send_text(wfile, "Id сотрудника сохранён: " + value)
        else:
            send_text(wfile, "Ошибка: неизвестное поле. Доступно 'телефон' и 'id'.")
            send_prompt(wfile, session)
            return
        users[login]["approved"] = False
        for n in notices:
            if n["login"] == login:
                n["filled"] = True
        save_users()
        save_notices()
    send_text(wfile, "Профиль обновлён. Аккаунт отправлен на проверку администратору.")
    send_prompt(wfile, session)


def do_send(wfile, session, line):
    words = line.split()
    if len(words) != 2:
        send_text(wfile, "Ошибка формата. Нужно: написать <логин>")
        send_prompt(wfile, session)
        return
    target = words[1]
    with lock:
        if target not in users:
            send_text(wfile, "Ошибка: такого пользователя нет в сети.")
            send_prompt(wfile, session)
            return
        if users[session["login"]]["role"] == "гость" and not users[session["login"]]["approved"]:
            send_text(wfile, "Ошибка: ваш аккаунт ещё не проверен. Отредактируйте профиль и дождитесь подтверждения администратора.")
            send_prompt(wfile, session)
            return
        if target == session["login"]:
            send_text(wfile, "Ошибка: нельзя написать сообщение самому себе.")
            send_prompt(wfile, session)
            return
        session["target"] = target
        session["screen"] = "compose"
    send_text(wfile, "Введите текст сообщения одной строкой. Для отмены введите: отмена")
    send_prompt(wfile, session)


def do_compose(wfile, session, line):
    text = line.strip()
    if text == "отмена":
        session["screen"] = "user"
        send_text(wfile, "Сообщение не отправлено.")
        send_prompt(wfile, session)
        return
    if text == "":
        send_text(wfile, "Ошибка: пустое сообщение. Введите текст или 'отмена'.")
        send_prompt(wfile, session)
        return
    with lock:
        box = messages.get(session["target"], [])
        box.append({
            "from": session["login"],
            "text": text,
            "time": time.strftime("%Y-%m-%d %H:%M"),
            "read": False
        })
        messages[session["target"]] = box
        save_messages()
    session["screen"] = "user"
    send_text(wfile, "Сообщение отправлено пользователю " + session["target"] + ".")
    send_prompt(wfile, session)


def do_show_profile(wfile, session):
    u = users[session["login"]]
    send_text(wfile, "Ваш профиль:")
    send_text(wfile, "  логин: " + session["login"])
    send_text(wfile, "  права: " + u["role"])
    send_text(wfile, "  телефон: " + (u["phone"] if u["phone"] else "не указан"))
    send_text(wfile, "  id сотрудника: " + (u["emp_id"] if u["emp_id"] else "не указан"))
    if u["role"] == "гость" and not u["approved"]:
        send_text(wfile, "  статус: ожидает проверки администратора")


def do_notices(wfile, session):
    with lock:
        if len(notices) == 0:
            send_text(wfile, "Новых заявок нет.")
            send_prompt(wfile, session)
            return
        send_text(wfile, "Заявки на проверку:")
        for n in notices:
            filled = "профиль заполнен"
            if not n["filled"]:
                filled = "профиль не заполнен"
            send_text(wfile, "  " + n["login"] + " — запросил права: " + n["requested_role"] + " (" + filled + ")")
    send_prompt(wfile, session)


def do_approve(wfile, session, line):
    words = line.split()
    if len(words) != 2:
        send_text(wfile, "Ошибка формата. Нужно: подтвердить <логин>")
        send_prompt(wfile, session)
        return
    login = words[1]
    with lock:
        if login not in users:
            send_text(wfile, "Ошибка: такого пользователя нет в сети.")
            send_prompt(wfile, session)
            return
        users[login]["role"] = users[login]["requested_role"]
        users[login]["approved"] = True
        save_users()
        for i in range(len(notices)):
            if notices[i]["login"] == login:
                notices.pop(i)
                save_notices()
                break
    send_text(wfile, "Права выданы: " + login + " теперь " + users[login]["role"] + ".")
    send_prompt(wfile, session)


def handle_command(wfile, session, line, ip):
    screen = session["screen"]
    words = line.split()

    if screen == "login":
        if line == "назад":
            session["screen"] = "main"
            send_prompt(wfile, session)
            return
        do_login(wfile, session, line, ip)
        return

    if screen == "register":
        if line == "назад":
            session["screen"] = "main"
            send_prompt(wfile, session)
            return
        do_register(wfile, session, line)
        return

    if screen == "edit":
        if line == "назад":
            session["screen"] = "user"
            send_prompt(wfile, session)
            return
        do_edit(wfile, session, line)
        return

    if screen == "compose":
        do_compose(wfile, session, line)
        return

    if screen == "main":
        if words == []:
            send_text(wfile, "Ошибка: пустая команда. Введите help для списка команд.")
            send_prompt(wfile, session)
            return
        cmd = words[0]
        if cmd == "help":
            help_main(wfile)
            send_prompt(wfile, session)
            return
        if cmd == "вход":
            session["screen"] = "login"
            send_prompt(wfile, session)
            return
        if cmd == "регистрация":
            session["screen"] = "register"
            send_prompt(wfile, session)
            return
        if cmd == "назад":
            raise SystemExit
        send_text(wfile, "Ошибка: неизвестная команда '" + line + "'. Введите help для списка команд.")
        send_prompt(wfile, session)
        return

    if screen == "user":
        if words == []:
            send_text(wfile, "Ошибка: пустая команда. Введите help для списка команд.")
            send_prompt(wfile, session)
            return
        cmd = words[0]
        if cmd == "help":
            help_user(wfile, session)
            send_prompt(wfile, session)
            return
        if cmd == "профиль":
            do_show_profile(wfile, session)
            send_prompt(wfile, session)
            return
        if cmd == "редактировать":
            session["screen"] = "edit"
            send_text(wfile, "Редактирование профиля. Примеры: телефон +79001234567 | id A-101 | назад")
            send_prompt(wfile, session)
            return
        if cmd == "написать":
            do_send(wfile, session, line)
            return
        if cmd == "сообщения":
            print_inbox(wfile, session["login"])
            send_prompt(wfile, session)
            return
        if cmd == "заявки":
            if users[session["login"]]["role"] == "админ":
                do_notices(wfile, session)
            else:
                send_text(wfile, "Ошибка: команда доступна только администраторам.")
                send_prompt(wfile, session)
            return
        if cmd == "подтвердить":
            if users[session["login"]]["role"] == "админ":
                do_approve(wfile, session, line)
            else:
                send_text(wfile, "Ошибка: команда доступна только администраторам.")
                send_prompt(wfile, session)
            return
        if cmd == "назад":
            send_text(wfile, "Вы вышли из аккаунта.")
            session["screen"] = "main"
            session["login"] = None
            send_prompt(wfile, session)
            return
        send_text(wfile, "Ошибка: неизвестная команда '" + line + "'. Введите help для списка команд.")
        send_prompt(wfile, session)
        return


def handle_client(conn, addr):
    ip = addr[0]
    session = {"screen": "main", "login": None, "target": None}
    rfile = conn.makefile("r", encoding="utf-8", newline="\n")
    wfile = conn.makefile("w", encoding="utf-8", newline="\n")
    try:
        send_text(wfile, "Добро пожаловать в корпоративную сеть!")
        send_text(wfile, "Введите help для списка команд.")
        send_prompt(wfile, session)
        while True:
            line = rfile.readline()
            if not line:
                break
            line = line.rstrip("\r\n")
            try:
                handle_command(wfile, session, line, ip)
            except SystemExit:
                break
    except (ConnectionResetError, OSError):
        pass
    finally:
        conn.close()


def main():
    load_data()
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("0.0.0.0", PORT))
    server.listen(10)
    print("Сервер корпоративной сети запущен на порту " + str(PORT))
    while True:
        conn, addr = server.accept()
        t = threading.Thread(target=handle_client, args=(conn, addr))
        t.daemon = True
        t.start()


main()
