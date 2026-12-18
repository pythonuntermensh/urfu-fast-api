# urfu-fast-api

Два FastAPI-сервиса с хранением данных в SQLite и упаковкой в Docker:
- `todo_app` - ToDo-сервис (CRUD для задач)
- `shorturl_app` - сервис сокращения ссылок

## Локальный запуск

ToDo-сервис:
```bash
cd todo_app
pip install -r requirements.txt
DB_PATH=./todo.db uvicorn main:app --host 0.0.0.0 --port 8000
```
Swagger: `http://localhost:8000/docs`

Short URL сервис:
```bash
cd shorturl_app
pip install -r requirements.txt
DB_PATH=./shorturl.db uvicorn main:app --host 0.0.0.0 --port 8001
```
Swagger: `http://localhost:8001/docs`

## Запуск через Docker

Создать тома:
```bash
docker volume create todo_data
docker volume create shorturl_data
```

Собрать образы:
```bash
docker build -t todo-service:latest todo_app/
docker build -t shorturl-service:latest shorturl_app/
```

Запустить контейнеры:
```bash
docker run -d -p 8000:80 -v todo_data:/app/data todo-service:latest
docker run -d -p 8001:80 -v shorturl_data:/app/data shorturl-service:latest
```
