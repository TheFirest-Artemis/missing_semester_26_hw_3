Отчёт о проверках - в REPORT.md

## Файлы

| Файл | Назначение |
|---|---|
| `Dockerfile` | образ приложения |
| `.dockerignore` | что не отправлять в контекст сборки |
| `compose.yaml` | 8–10 баллов |
| `compose.sqlite.yaml` | 6 баллов |
| `.env.example` | шаблон настроек |
| `scripts/check.py` | скрипт |

## Настройки

```sh
cp .env.example .env
```

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `HOST_PORT` | `8080` | порт на компьютере |
| `APP_PORT` | `8000` | порт приложения в контейнере |
| `GREETING` | `Hello, Docker!` | текст поля `greeting` |

## 6 баллов

```sh
docker compose -f compose.sqlite.yaml up -d --build
curl http://127.0.0.1:8080/
docker compose -f compose.sqlite.yaml down
```

Данные SQLite хранятся в именованном volume `app-data` (`/data`).

## 8-10 баллов

```sh
docker compose up -d --build --wait
curl http://127.0.0.1:8080/
curl -X POST http://127.0.0.1:8080/increment
docker compose down
```

- `app`: `STORAGE=redis`, `REDIS_URL=redis://redis:6379/0`, healthcheck по `/healthz`, запускается после healthy `redis`;
  UID 10001, read-only файловая система, лимиты 256 MiB RAM и 1 CPU.
- `redis`: `redis:7.4-alpine`, AOF (`--appendonly yes`), volume `redis-data` в `/data`, healthcheck `redis-cli ping`

## 10 баллов

```sh
python3 scripts/check.py
```