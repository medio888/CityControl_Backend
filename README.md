# CityControl Backend

Платформа управления обращениями по городской инфраструктуре (первая целевая территория — г. Бишкек, Кыргызская Республика).

## Стек технологий
- Python 3.13 / Django 5.2 LTS / Django REST Framework
- PostgreSQL 17 + PostGIS 3.5
- JWT (SimpleJWT) + подтверждение регистрации через Email (6-значный OTP)
- OpenAPI 3 / Swagger UI (`drf-spectacular`)
- Docker / Docker Compose, `pytest`, `ruff`

## Быстрый старт (локально)

1. Скопируйте переменные окружения:
   ```bash
   cp .env.example .env
   ```
2. Запустите PostgreSQL + PostGIS через Docker:
   ```bash
   docker compose up -d db
   ```
3. Установите зависимости и примените миграции:
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   python manage.py migrate
   ```
4. Создайте администратора и запустите сервер:
   ```bash
   python manage.py createsuperuser
   python manage.py runserver
   ```
5. Документация API доступна по адресу: `http://127.0.0.1:8000/api/docs/`

## Основные группы API (`/api/v1/`)
- `/api/v1/auth/` — регистрация, подтверждение email кодом, повторная отправка, вход, refresh JWT, профиль `/me/`, управление пользователями `/users/`
- `/api/v1/organizations/` — муниципальные и обслуживающие организации
- `/api/v1/departments/` — подразделения организаций
- `/api/v1/categories/` — категории проблем городской инфраструктуры
- `/api/v1/reports/` — обращения граждан, смена статусов, история изменений, геоданные Бишкека
- `/api/v1/assignments/` — назначение и переназначение исполнителей и подразделений
- `/api/v1/comments/` — публичные и внутренние комментарии к обращениям
- `/api/v1/attachments/` — загрузка и просмотр фотографий/файлов обращений
- `/api/v1/notifications/` — уведомления пользователей и отметка о прочтении
- `/api/v1/analytics/` — сводная аналитика для руководителей и журнал аудита
