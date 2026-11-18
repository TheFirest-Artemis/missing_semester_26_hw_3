# Отчёт по ДЗ Docker

## 4 балла

```sh
docker build -t counter-app .
```

Порт 8080 хоста публикуется на порт 8000 контейнера, приветствие передаётся через переменную `GREETING`.

```sh
docker run -d --name counter -p 8080:8000 -e GREETING="Привет от Артёма" counter-app
```

```
$ docker ps
CONTAINER ID   IMAGE         COMMAND           CREATED          STATUS         PORTS                                         NAMES
3c1ac8031e29   counter-app   "python app.py"   10 seconds ago   Up 9 seconds   0.0.0.0:8080->8000/tcp, [::]:8080->8000/tcp   counter
```

### Проверка счётчика

```
$ curl -sS http://127.0.0.1:8080/
{"greeting": "Привет от Артёма", "count": 0, "hostname": "3c1ac8031e29", "storage": "sqlite"}
$ curl -sS -X POST http://127.0.0.1:8080/increment
{"greeting": "Привет от Артёма", "count": 1, "hostname": "3c1ac8031e29", "storage": "sqlite"}
$ curl -sS -X POST http://127.0.0.1:8080/increment
{"greeting": "Привет от Артёма", "count": 2, "hostname": "3c1ac8031e29", "storage": "sqlite"}
$ curl -sS -X POST http://127.0.0.1:8080/increment
{"greeting": "Привет от Артёма", "count": 3, "hostname": "3c1ac8031e29", "storage": "sqlite"}
$ curl -sS http://127.0.0.1:8080/
{"greeting": "Привет от Артёма", "count": 3, "hostname": "3c1ac8031e29", "storage": "sqlite"}
$ curl -sS http://127.0.0.1:8080/healthz
{"status": "alive"}
$ curl -sS http://127.0.0.1:8080/readyz
{"status": "ready", "storage": "sqlite"}
```

### Логи
```
$ docker logs counter
2026-11-18 15:32:14,178 listening port=8000 storage=sqlite
2026-11-18 15:33:16,690 http 192.168.65.1 "GET / HTTP/1.1" 200 -
2026-11-18 15:34:00,152 http 192.168.65.1 "POST /increment HTTP/1.1" 200 -
2026-11-18 15:34:10,374 http 192.168.65.1 "POST /increment HTTP/1.1" 200 -
2026-11-18 15:34:11,775 http 192.168.65.1 "POST /increment HTTP/1.1" 200 -
2026-11-18 15:34:18,065 http 192.168.65.1 "GET / HTTP/1.1" 200 -
```

Приветствие передано через `GREETING`, счётчик увеличивается на каждый `POST /increment`, `GET /` его не меняет.

## 6 баллов

### Сохранение счётчика после удаления контейнера

Накручиваю счётчик:

```
$ curl -sS -X POST http://127.0.0.1:8080/increment
{"greeting": "Hello from Artem2", "count": 1, "hostname": "91907c8a2548", "storage": "sqlite"}% 
$ curl -sS -X POST http://127.0.0.1:8080/increment
{"greeting": "Hello from Artem2", "count": 2, "hostname": "91907c8a2548", "storage": "sqlite"}%   
$ curl -sS -X POST http://127.0.0.1:8080/increment
{"greeting": "Hello from Artem2", "count": 3, "hostname": "91907c8a2548", "storage": "sqlite"}%    
$ curl -sS http://127.0.0.1:8080/
{"greeting": "Hello from Artem2", "count": 3, "hostname": "91907c8a2548", "storage": "sqlite"}%  
```

Удаляю контейнер:

```
$ docker compose down
[+] down 2/2
 ✔ Container ipr_hw_3-app-1 Removed                                                                                                                0.1s
 ✔ Network ipr_hw_3_default Removed       
$ docker compose ps -a
NAME      IMAGE     COMMAND   SERVICE   CREATED   STATUS    PORTS
$ docker volume ls
DRIVER    VOLUME NAME
local     ipr_hw_3_app-data
```

Создаю контейнер заново:

```
$ docker compose up -d
[+] up 2/2
 ✔ Network ipr_hw_3_default Created                                                                                                                0.0s
 ✔ Container ipr_hw_3-app-1 Started
$ curl -sS http://127.0.0.1:8080/
{"greeting": "Hello from Artem2", "count": 3, "hostname": "d48ba9fee6d2", "storage": "sqlite"}% 
```

Контейнер новый, счётчик тот же

## 8 баллов

`compose.yaml`: сервисы `app` и `redis`, AOF включён, данные Redis в volume `redis-data`, healthcheck у обоих, наружу опубликован только порт `app`.

```
$ docker compose ps
NAME               STATUS                    PORTS
ipr_hw_3-app-1     Up 39 seconds (healthy)   0.0.0.0:8080->8000/tcp
ipr_hw_3-redis-1   Up 44 seconds (healthy)   6379/tcp
```

### down / up:
```
$ curl -sS http://127.0.0.1:8080/
{"greeting": "Hello from Artem2", "count": 3, "hostname": "8a5c29026d4a", "storage": "redis"}
$ docker compose down
$ docker compose up -d --wait
$ curl -sS http://127.0.0.1:8080/
{"greeting": "Hello from Artem2", "count": 3, "hostname": "e79723cf6ca3", "storage": "redis"}
```

### Redis остановлен:
```
$ docker compose stop redis
$ curl -s -o /dev/null -w 'healthz:   %{http_code}\n' http://127.0.0.1:8080/healthz
healthz:   200
$ curl -s -o /dev/null -w 'readyz:    %{http_code}\n' http://127.0.0.1:8080/readyz
readyz:    503
$ curl -s -o /dev/null -w 'increment: %{http_code}\n' -X POST http://127.0.0.1:8080/increment
increment: 503
$ curl -sS http://127.0.0.1:8080/readyz
{"error": "storage_unavailable"}
```

### Redis запущен снова:
```
$ docker compose start redis
$ curl -sS http://127.0.0.1:8080/
{"greeting": "Hello from Artem2", "count": 3, "hostname": "e79723cf6ca3", "storage": "redis"}
$ curl -sS -X POST http://127.0.0.1:8080/increment
{"greeting": "Hello from Artem2", "count": 4, "hostname": "e79723cf6ca3", "storage": "redis"}
```

`GET /` вернул N = 3, следующий POST N + 1 = 4; `hostname` тот же, приложение не перезапускалось.

## 10 баллов

`compose.yaml`: у `app` `user: "10001"`, `read_only: true`, лимиты `256M` RAM и `1` CPU.

```
$ docker compose exec app id
uid=10001(appuser) gid=10001(appuser) groups=10001(appuser)
$ docker compose exec app touch /test
touch: cannot touch '/test': Read-only file system
$ docker inspect -f 'ReadOnly={{.HostConfig.ReadonlyRootfs}} Memory={{.HostConfig.Memory}} NanoCpus={{.HostConfig.NanoCpus}}' ipr_hw_3-app-1
ReadOnly=true Memory=268435456 NanoCpus=1000000000
```

Скрипт `scripts/check.py`, два запуска подряд (вывод не весь):

```
$ python3 scripts/check.py && python3 scripts/check.py
[21:11:52] Тестовый проект: hwcheck-1795025512-20569
[21:12:05] GET / -> count=0
[21:12:05] после 5 POST /increment -> count=5
[21:12:11] контейнер новый (623bacd6974f -> 101fe19e6fbc), count=5 сохранён
[21:12:12] GET /healthz -> 200
[21:12:12] GET /readyz -> 503
[21:12:12] POST /increment -> 503
[21:12:12] GET / -> count=5
[21:12:12] POST /increment -> count=6
[21:12:53] копия сохранена: backups/redis-hwcheck-1795025512-20569.tar.gz
 ✔ Volume hwcheck-1795025512-20569_redis-data Removed
[21:12:53] ok
[21:12:53] Тестовый проект: hwcheck-1795025573-20733
[21:13:05] GET / -> count=0
[21:13:05] после 5 POST /increment -> count=5
[21:13:11] контейнер новый (6c14719d6b19 -> 5592c6cd930f), count=5 сохранён
[21:13:11] GET /healthz -> 200
[21:13:12] GET /readyz -> 503
[21:13:12] POST /increment -> 503
[21:13:12] GET / -> count=5
[21:13:12] POST /increment -> count=6
[21:13:12] копия сохранена: backups/redis-hwcheck-1795025573-20733.tar.gz
 ✔ Volume hwcheck-1795025573-20733_redis-data Removed
[21:13:13] ok
```