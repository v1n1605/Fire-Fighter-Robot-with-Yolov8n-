"""Kelola akun admin InfernoGuard di database MySQL (Laragon)."""
import argparse
import ast
from contextlib import closing
from getpass import getpass
from pathlib import Path
import sys

import mysql.connector
from werkzeug.security import generate_password_hash

DEFAULT_DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "",
    "database": "api_robot",
}

ADMINS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS admins (
    id INT NOT NULL AUTO_INCREMENT,
    username VARCHAR(128) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_admins_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""


def load_db_config():
    app_path = Path(__file__).resolve().parent / "app.py"
    if app_path.is_file():
        tree = ast.parse(app_path.read_text(encoding="utf-8-sig"), filename=str(app_path))
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "DB_CONFIG":
                        value = ast.literal_eval(node.value)
                        if isinstance(value, dict):
                            return {**DEFAULT_DB_CONFIG, **value}
    return dict(DEFAULT_DB_CONFIG)


def connect_db():
    config = load_db_config()
    return mysql.connector.connect(**config)


def ensure_table(conn):
    with closing(conn.cursor()) as cursor:
        cursor.execute(ADMINS_TABLE_SQL)
        conn.commit()


def prompt_password(supplied=None):
    if supplied is not None:
        password = supplied
    else:
        password = getpass("Masukkan kata sandi: ")
        confirm = getpass("Ulangi kata sandi: ")
        if password != confirm:
            raise ValueError("Konfirmasi kata sandi tidak cocok.")
    if not password or len(password) < 4:
        raise ValueError("Kata sandi minimal 4 karakter.")
    if len(password) > 512:
        raise ValueError("Kata sandi maksimal 512 karakter.")
    return password


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="Buat tabel admins di MySQL jika belum ada.")

    p_create = sub.add_parser("create", help="Buat akun admin baru.")
    p_create.add_argument("username", help="Nama pengguna admin")
    p_create.add_argument("--password", help="Kata sandi (opsional; jika kosong akan diminta secara interaktif)")

    p_passwd = sub.add_parser("passwd", help="Ubah kata sandi admin yang sudah ada.")
    p_passwd.add_argument("username", help="Nama pengguna admin")
    p_passwd.add_argument("--password", help="Kata sandi baru (opsional; jika kosong akan diminta secara interaktif)")

    sub.add_parser("list", help="Tampilkan daftar akun admin.")

    p_delete = sub.add_parser("delete", help="Hapus akun admin.")
    p_delete.add_argument("username", help="Nama pengguna admin")

    args = parser.parse_args()

    try:
        with closing(connect_db()) as conn:
            ensure_table(conn)

            if args.command == "init":
                print("Tabel admins siap di database MySQL.")
                return

            if args.command == "list":
                with closing(conn.cursor(dictionary=True)) as cursor:
                    cursor.execute("SELECT id, username, created_at FROM admins ORDER BY id ASC")
                    rows = cursor.fetchall()
                if not rows:
                    print("Belum ada akun admin.")
                    return
                for row in rows:
                    print(f"#{row['id']}  {row['username']}  (dibuat: {row['created_at']})")
                return

            username = args.username.strip()
            if not username or len(username) > 128:
                raise ValueError("Nama pengguna harus 1-128 karakter.")

            if args.command == "create":
                password = prompt_password(args.password)
                pw_hash = generate_password_hash(password)
                with closing(conn.cursor()) as cursor:
                    cursor.execute("SELECT id FROM admins WHERE username = %s", (username,))
                    if cursor.fetchone() is not None:
                        raise ValueError(f"Admin '{username}' sudah ada. Gunakan perintah 'passwd' untuk mengganti kata sandi.")
                    cursor.execute(
                        "INSERT INTO admins (username, password_hash) VALUES (%s, %s)",
                        (username, pw_hash),
                    )
                    conn.commit()
                print(f"Admin '{username}' berhasil dibuat di MySQL.")
                return

            if args.command == "passwd":
                password = prompt_password(args.password)
                pw_hash = generate_password_hash(password)
                with closing(conn.cursor()) as cursor:
                    cursor.execute(
                        "UPDATE admins SET password_hash = %s WHERE username = %s",
                        (pw_hash, username),
                    )
                    if cursor.rowcount == 0:
                        raise ValueError(f"Admin '{username}' tidak ditemukan.")
                    conn.commit()
                print(f"Kata sandi admin '{username}' berhasil diperbarui.")
                return

            if args.command == "delete":
                with closing(conn.cursor()) as cursor:
                    cursor.execute("DELETE FROM admins WHERE username = %s", (username,))
                    if cursor.rowcount == 0:
                        raise ValueError(f"Admin '{username}' tidak ditemukan.")
                    conn.commit()
                print(f"Admin '{username}' berhasil dihapus.")
    except (ValueError, mysql.connector.Error) as exc:
        print(f"Gagal: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
