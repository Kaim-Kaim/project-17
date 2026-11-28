import socket
import sys


def main():
    host = "server"
    if len(sys.argv) > 1:
        host = sys.argv[1]
    try:
        sock = socket.create_connection((host, 7777))
    except OSError:
        print("Не удалось подключиться к серверу.")
        print("Проверьте, что контейнер сервера запущен: docker ps")
        return
    sock.settimeout(None)
    buf = ""
    try:
        while True:
            while not buf.endswith("> "):
                data = sock.recv(4096)
                if not data:
                    print("\nСервер закрыл соединение.")
                    return
                buf += data.decode("utf-8")
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    print(line)
            print(buf, end="", flush=True)
            buf = ""
            cmd = input("")
            sock.sendall((cmd + "\n").encode("utf-8"))
    except ConnectionResetError:
        print("\nСоединение потеряно.")
    except (KeyboardInterrupt, EOFError):
        print("\nСоединение закрыто.")
    finally:
        sock.close()


main()
