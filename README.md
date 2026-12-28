# Dify Sandbox

Сервер Python 3.11+ принимает задания Python и Node.js. Для каждого задания он запускает отдельный Linux-контейнер через Docker с обязательным runtime gVisor (`runsc`). Локального исполнения нет. В проекте нет исходников Go и этапа сборки Go. Docker и gVisor являются внешними системными зависимостями.

## Подготовка

Используйте выделенную Linux-машину или ВМ с Docker Engine, зарегистрированным runtime runsc и действующими ограничениями cgroups. На Windows можно запустить API, но для выполнения заданий нужен доступ к такому Linux-демону. Обычной установки Docker Desktop недостаточно.

Доступ к Docker даёт серверу широкие полномочия на машине. Защитите сокет и API, не размещайте на машине ценные данные. Используйте отдельную конфигурацию Docker без автоматически передаваемых прокси и секретов. Доверяйте только проверенным образам и зависимостям. Перед эксплуатацией проверьте изоляцию и ограничения ресурсов на целевой машине.

```bash
uv sync --locked
docker info --format '{{json .Runtimes}}'
docker build -f docker/Dockerfile -t dify-worker:local .
TEST_RUNSC=1 uv run --locked python -m unittest discover -s tests -v
export API_KEY="$(uv run python -c 'import secrets; print(secrets.token_hex(32))')"
uv run --locked dify-sandbox
```

Сохраните ключ в менеджере секретов и задайте то же значение в Dify. По умолчанию сервер слушает 127.0.0.1 на порту 8194. Адрес меняют через `SANDBOX_HOST` и `SANDBOX_PORT`. Для доступа с других машин используйте закрытую сеть и TLS. Публичный GET /health проверяет только API.

```bash
curl http://127.0.0.1:8194/v1/sandbox/run \
  -H "X-Api-Key: $API_KEY" -H "Content-Type: application/json" \
  -d '{"language":"python3","code":"print(42)","enable_network":false}'
```

## Ограничения и совместимость

- POST /v1/sandbox/run принимает JSON с языком `python3` или `nodejs`. Ответ содержит `code`, `message` и `data` с полями `stdout`, `stderr`, `error`, `exit_code`. Ошибки инфраструктуры возвращают HTTP 503. Коды выхода 125–127 зарезервированы Docker.
- Внешняя сеть и preload запрещены. Если клиент запрашивает их, сервер возвращает HTTP 400. Настройте клиент Dify на отправку `enable_network=false`.
- Контейнер работает без root и capabilities, с корневой ФС только для чтения и временным /tmp размером 32 МиБ. Запрошенные лимиты составляют 1 CPU, 256 МиБ памяти и 64 процесса. Тело запроса и каждый поток вывода ограничены 1 МиБ.
- Переменные `WORKER_TIMEOUT`, `MAX_WORKERS`, `MAX_REQUESTS` по умолчанию равны 5 секундам, 4 параллельным заданиям и 50 запросам с учётом очереди. Запускайте один процесс API на экземпляр. Для защиты от перегрузки ограничьте частоту запросов на входе.
- GET /v1/sandbox/dependencies и GET /v1/sandbox/dependencies/refresh с параметром `language=python3` читают пакеты образа. POST /v1/sandbox/dependencies/update возвращает 409. Измените `dependencies/python-requirements.txt` и пересоберите образ. Имя образа задаётся через `SANDBOX_IMAGE`.
- Старый config.yaml больше не читается. Для проверки API без Docker выполните `uv run --locked python -m unittest discover -s tests -v`. Интеграционный тест при этом пропускается.
