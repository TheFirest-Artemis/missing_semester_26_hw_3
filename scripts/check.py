#!/usr/bin/env python3
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
N = int(os.environ.get("N", "5"))
PROJECT = f"hwcheck-{int(time.time())}-{os.getpid()}"
VOLUME = f"{PROJECT}_redis-data"
BACKUP_DIR = ROOT / "backups"
BACKUP_FILE = f"redis-{PROJECT}.tar.gz"
APP_PORT = "8000"
HTTP_TIMEOUT = 5
CMD_TIMEOUT = 180
ENV = {**os.environ, "HOST_PORT": "0", "APP_PORT": APP_PORT}
stage = "подготовка"
base_url = ""


class CheckError(Exception):
    pass


def log(message):
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def set_stage(name):
    global stage
    stage = name
    log(f"=== {name} ===")


def run(*args, capture=False, timeout=CMD_TIMEOUT):
    try:
        result = subprocess.run(
            args, cwd=ROOT, env=ENV, check=True, text=True, timeout=timeout,
            stdout=subprocess.PIPE if capture else None,
        )
    except subprocess.CalledProcessError as exc:
        raise CheckError(f"команда {' '.join(args)} завершилась с кодом {exc.returncode}")
    except subprocess.TimeoutExpired:
        raise CheckError(f"команда {' '.join(args)} не завершилась за {timeout} с")
    return result.stdout or ""


def dc(*args, **kwargs):
    return run("docker", "compose", "-p", PROJECT, *args, **kwargs)


def http(method, path):
    data = b"" if method == "POST" else None
    req = urllib.request.Request(base_url + path, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code, None
    except (OSError, ValueError):
        return 0, None


def request(method, path):
    code, body = http(method, path)
    if code != 200 or body is None:
        raise CheckError(f"{method} {path}: ожидался код 200, получен {code}")
    return body


def expect_code(expected, method, path):
    code, _ = http(method, path)
    if code != expected:
        raise CheckError(f"{method} {path}: ожидался код {expected}, получен {code}")
    log(f"{method} {path} -> {code}")


def expect_count(expected, body):
    if body.get("count") != expected:
        raise CheckError(f"ожидался count={expected}, получен {body.get('count')!r}")


def wait_ready(timeout):
    deadline = time.monotonic() + timeout
    while True:
        code, _ = http("GET", "/readyz")
        if code == 200:
            log("GET /readyz -> 200")
            return
        if time.monotonic() >= deadline:
            raise CheckError(f"приложение не стало готовым за {timeout} с")
        time.sleep(1)


def resolve_port():
    global base_url
    lines = dc("port", "app", APP_PORT, capture=True).split()
    if not lines:
        raise CheckError("не удалось узнать опубликованный порт app")
    port = lines[0].rsplit(":", 1)[1]
    base_url = f"http://127.0.0.1:{port}"
    log(f"app на {base_url}")


def volume_exists():
    result = subprocess.run(
        ["docker", "volume", "inspect", VOLUME],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=CMD_TIMEOUT,
    )
    return result.returncode == 0


def cleanup():
    log(f"Очистка: удаляю тестовый проект {PROJECT}")
    try:
        subprocess.run(
            ["docker", "compose", "-p", PROJECT, "down", "-v", "--remove-orphans"],
            cwd=ROOT, env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=CMD_TIMEOUT,
        )
    except Exception as exc:
        print(f"Не удалось очистить проект {PROJECT}: {exc}", file=sys.stderr)


def on_sigterm(signum, frame):
    raise SystemExit(143)


def scenario():
    log(f"Тестовый проект: {PROJECT}")

    set_stage("1. Запуск проекта с пустым хранилищем")
    dc("up", "-d", "--build", "--wait", "--wait-timeout", "120")
    resolve_port()
    wait_ready(30)

    set_stage(f"2. Счётчик: 0 -> {N}")
    expect_count(0, request("GET", "/"))
    log("GET / -> count=0")
    for _ in range(N):
        request("POST", "/increment")
    body = request("GET", "/")
    expect_count(N, body)
    log(f"после {N} POST /increment -> count={N}")
    host_before = body["hostname"]

    set_stage("3. Пересоздание только контейнера app")
    dc("up", "-d", "--no-deps", "--force-recreate", "--wait", "--wait-timeout", "60", "app")
    resolve_port()
    wait_ready(30)
    body = request("GET", "/")
    expect_count(N, body)
    host_after = body["hostname"]
    if host_before == host_after:
        raise CheckError("hostname не изменился - контенер не пересоздан")
    log(f"контейнер новый ({host_before} -> {host_after}), count={N} сохранён")

    set_stage("4a. Redis остановлен")
    dc("stop", "redis")
    expect_code(200, "GET", "/healthz")
    expect_code(503, "GET", "/readyz")
    expect_code(503, "POST", "/increment")

    set_stage("4b. Redis запущен снова")
    dc("start", "redis")
    wait_ready(60)
    expect_count(N, request("GET", "/"))
    log(f"GET / -> count={N}")
    body = request("POST", "/increment")
    expect_count(N + 1, body)
    log(f"POST /increment -> count={N + 1}")
    if body["hostname"] != host_after:
        raise CheckError("контейнер app был перезапущен")

    set_stage("5. Резервная копия данных Redis")
    dc("stop", "app", "redis")
    if not volume_exists():
        raise CheckError(f"volume {VOLUME} не найден")
    BACKUP_DIR.mkdir(exist_ok=True)
    run("docker", "run", "--rm", "--entrypoint", "tar",
        "-v", f"{VOLUME}:/data:ro",
        "-v", f"{BACKUP_DIR}:/backup",
        "redis:7.4-alpine", "-czf", f"/backup/{BACKUP_FILE}", "-C", "/data", ".")
    backup = BACKUP_DIR / BACKUP_FILE
    if not backup.is_file() or backup.stat().st_size == 0:
        raise CheckError("файл резервной копии не создан или пустой")
    listing = run("docker", "run", "--rm", "--entrypoint", "tar",
                  "-v", f"{BACKUP_DIR}:/backup:ro",
                  "redis:7.4-alpine", "-tvzf", f"/backup/{BACKUP_FILE}", capture=True)
    print(listing, end="")
    if "appendonlydir" not in listing:
        raise CheckError("в копии нет каталога appendonlydir")
    log(f"копия сохранена: backups/{BACKUP_FILE}")

    set_stage("6. Удаление тестового проекта вместе с volumes")
    dc("down", "-v", "--remove-orphans")
    if volume_exists():
        raise CheckError(f"volume {VOLUME} не удалён")

    log("ok")


def main():
    signal.signal(signal.SIGTERM, on_sigterm)
    try:
        scenario()
        return 0
    except CheckError as exc:
        print(f"error на этапе {stage}: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(f"Прервано на этапе {stage}", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"error на этапе {stage}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        cleanup()


if __name__ == "__main__":
    sys.exit(main())