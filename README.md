# Mini CRM — распределение лидов между операторами

Небольшой сервис на FastAPI для тестового задания: мини-CRM, которая распределяет обращения (лиды) между операторами с учётом:

- активности оператора (active / inactive),
- лимита нагрузки,
- весов (компетенций) по каждому источнику (боту).

---

## Технологический стек

- Python 3.11+
- FastAPI
- SQLAlchemy
- SQLite (файл `mini_crm.db`)
- Uvicorn (ASGI-сервер)

Миграции, Docker и тесты в рамках задачи **не реализованы**, но структура кода позволяет их добавить.

---

## Как запустить локально

### 1. Клонировать и зайти в проект

~~~bash
git clone <url_репозитория>
cd Mini-crm-test-task
~~~

### 2. Создать и активировать виртуальное окружение

~~~bash
python -m venv venv
# Linux/macOS
source venv/bin/activate
# Windows
venv\Scripts\activate
~~~

### 3. Установить зависимости

~~~bash
pip install -r requirements.txt
~~~

Минимальный `requirements.txt`:

~~~text
fastapi
uvicorn
sqlalchemy
pydantic
~~~

### 4. Запустить приложение

Из корня проекта:

~~~bash
uvicorn app.main:app --reload
~~~

Приложение будет доступно по адресу:

- API: http://127.0.0.1:8000
- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

При старте приложения автоматически создаётся база SQLite (`mini_crm.db`) и все таблицы.

---

## Структура проекта

Упрощённая структура:

~~~text
app/
  __init__.py
  main.py        # FastAPI-приложение и все эндпоинты
  db.py          # настройка SQLAlchemy, engine, SessionLocal, Base
  models.py      # модели SQLAlchemy
  schemas.py     # Pydantic-схемы
  services.py    # бизнес-логика (лиды, выбор оператора)
README.md
requirements.txt
~~~

---

## Модель данных

Все сущности описаны в `app/models.py`.

### Operator (оператор)

~~~text
operators
- id: int (PK)
- name: str
- is_active: bool        # может ли получать новые обращения
- load_limit: int        # максимальное число активных обращений
~~~

Связи:

- `contacts` — обращения, назначенные оператору.
- `source_weights` — веса оператора по источникам (через `OperatorSourceWeight`).

---

### Source (источник / бот)

~~~text
sources
- id: int (PK)
- name: str (уникальное имя источника)
~~~

Связи:

- `contacts` — обращения, пришедшие из этого источника.
- `operator_weights` — настроенные веса операторов для этого источника.

---

### OperatorSourceWeight (вес оператора для источника)

Конфигурация операторов для каждого источника.

~~~text
operator_source_weights
- id: int (PK)
- operator_id: int (FK -> operators.id)
- source_id: int (FK -> sources.id)
- weight: int              # числовой вес (компетенция/доля трафика)

Unique: (operator_id, source_id)
~~~

---

### Lead (лид)

~~~text
leads
- id: int (PK)
- external_id: str (unique)   # внешний идентификатор лида (телефон/email/id и т.п.)
~~~

Связи:

- `contacts` — все обращения этого лида.

> **Как определяется, что обращения принадлежат одному и тому же лиду**  
> Лид однозначно определяется по полю `external_id`.  
> При регистрации обращения система ищет `Lead` по `external_id`, и если не находит — создаёт нового.

---

### Contact (обращение / контакт)

~~~text
contacts
- id: int (PK)
- lead_id: int (FK -> leads.id)
- source_id: int (FK -> sources.id)
- operator_id: int | null (FK -> operators.id)
- created_at: datetime
- status: str ("open" по умолчанию)
~~~

Связи:

- `lead` — к какому лиду относится обращение.
- `source` — из какого источника пришло обращение.
- `operator` — назначенный оператор (может быть `NULL`).

> **Что считается нагрузкой оператора**  
> Нагрузка оператора = количество **открытых** обращений (`status = 'open'`) у этого оператора:
>
> ```sql
> SELECT COUNT(*)
> FROM contacts
> WHERE operator_id = :operator_id
>   AND status = 'open';
> ```

---

## Алгоритм распределения обращений

Основная бизнес-логика реализована в `app/services.py`.

### 1. Определение лида

При `POST /contacts`:

1. Берётся `lead_external_id` из тела запроса.
2. Выполняется поиск `Lead` по полю `external_id`.
3. Если лид найден — привязываем обращение к нему.
4. Если нет — создаётся новый `Lead` с этим `external_id`.

Все обращения с одинаковым `lead_external_id` относятся к одному и тому же лиду.

---

### 2. Поиск доступных операторов

Для заданного `source_id`:

1. Берём все записи `OperatorSourceWeight` для этого источника.
2. Через join достаём операторов.
3. Фильтруем:

   - `operator.is_active == True`;
   - `get_operator_load(operator.id) < operator.load_limit`,  
     где `get_operator_load` считает количество открытых (`status='open'`) контактов оператора.

В итоге формируется список кандидатов вида:

~~~python
[(operator1, weight1), (operator2, weight2), ...]
~~~

---

### 3. Распределение по весам

Среди отфильтрованных операторов выполняется случайный выбор с учётом веса:

~~~python
total = sum(weights)
r = random.uniform(0, total)
upto = 0
for operator, w in candidates:
    upto += w
    if upto >= r:
        return operator
~~~

Тем самым вероятность выбора оператора примерно равна:

~~~text
P(operator_i) ≈ weight_i / sum(weight_j)
~~~

Операторы, которые не активны или выбили лимит нагрузки, в список кандидатов не попадают вообще.

---

### 4. Если подходящих операторов нет

Если после фильтрации по активности и лимиту список кандидатов пуст:

- функция выбора оператора возвращает `None`;
- при создании `Contact` поле `operator_id` остаётся `NULL`.

То есть **обращение всё равно создаётся**, но без назначенного оператора.

Это выбранный вариант поведения вместо возврата 4xx-ошибки и описан здесь и в коде.

---

## API

Полная спецификация доступна в Swagger UI:  
http://127.0.0.1:8000/docs

Ниже — краткий обзор основных эндпоинтов.

### 1. Управление операторами

#### `POST /operators` — создать оператора

Пример запроса:

~~~json
{
  "name": "Operator 1",
  "is_active": true,
  "load_limit": 10
}
~~~

#### `GET /operators` — список операторов

#### `PATCH /operators/{operator_id}` — обновить оператора

Можно менять `name`, `is_active`, `load_limit`.

---

### 2. Источники и веса

#### `POST /sources` — создать источник (бота)

~~~json
{
  "name": "Bot A"
}
~~~

#### `GET /sources` — список источников

#### `PUT /sources/{source_id}/weights` — настроить веса операторов для источника

Удаляет старые настройки и создаёт новые.

~~~json
{
  "operators": [
    { "operator_id": 1, "weight": 10 },
    { "operator_id": 2, "weight": 30 }
  ]
}
~~~

---

### 3. Регистрация обращения

#### `POST /contacts`

Регистрирует новое обращение, автоматически выбирает оператора и создаёт запись `Contact`.

Пример запроса:

~~~json
{
  "lead_external_id": "user_123",
  "source_id": 1,
  "message": "some optional message"
}
~~~

Пример ответа (оператор найден):

~~~json
{
  "id": 5,
  "lead_id": 2,
  "source_id": 1,
  "operator": {
    "id": 1,
    "name": "Operator 1",
    "is_active": true,
    "load_limit": 10
  },
  "created_at": "2025-11-25T12:34:56.789000",
  "status": "open"
}
~~~

Пример ответа (подходящих операторов нет):

~~~json
{
  "id": 6,
  "lead_id": 2,
  "source_id": 1,
  "operator": null,
  "created_at": "2025-11-25T12:40:00.000000",
  "status": "open"
}
~~~

---

### 4. Просмотр состояния

#### `GET /leads`

Список всех лидов.

#### `GET /leads/{lead_id}`

Возвращает лида и его обращения:

~~~json
{
  "id": 2,
  "external_id": "user_123",
  "contacts": [
    {
      "id": 5,
      "lead_id": 2,
      "source_id": 1,
      "operator": { "...": "..." },
      "created_at": "2025-11-25T12:34:56.789000",
      "status": "open"
    }
  ]
}
~~~

---

### 5. Статистика распределения

#### `GET /stats/operators`

Простая статистика количества обращений по операторам и источникам.

Пример ответа:

~~~json
[
  {
    "operator_id": 1,
    "operator_name": "Operator 1",
    "source_id": 1,
    "source_name": "Bot A",
    "contacts_count": 2
  },
  {
    "operator_id": 2,
    "operator_name": "Operator 2",
    "source_id": 1,
    "source_name": "Bot A",
    "contacts_count": 7
  }
]
~~~

---

## Пример ручной проверки (через /docs)

1. **Создать операторов** (`POST /operators`):
   - Operator 1: `is_active=true`, `load_limit=2`
   - Operator 2: `is_active=true`, `load_limit=5`
2. **Создать источник** (`POST /sources`), например `Bot A`.
3. **Настроить веса операторов для источника** (`PUT /sources/{id}/weights`):
   ~~~json
   {
     "operators": [
       { "operator_id": 1, "weight": 10 },
       { "operator_id": 2, "weight": 30 }
     ]
   }
   ~~~
4. **Создать несколько обращений от одного лида** (`POST /contacts` с `lead_external_id="user_1"` 3 раза) и убедиться в `GET /leads` / `GET /leads/{id}`, что все обращения относятся к одному лиду.
5. **Создать ещё несколько обращений от разных лидов** (`user_2`, `user_3`, …) и посмотреть распределение по операторам через `GET /stats/operators`.
6. **Выключить операторов** (`PATCH /operators/{id}` с `is_active=false`) и сделать ещё одно обращение — в ответе у него будет `"operator": null`.

---

## Ограничения и возможные улучшения

- Нет аутентификации и авторизации.
- Нет миграций (Alembic) и Docker-конфигурации.
- Статус обращения всегда `"open"` — смена статуса и более продвинутая логика нагрузки могут быть добавлены отдельно.
- Распределение реализовано через простую случайную выборку по весам; при необходимости можно заменить на детерминированный алгоритм (например, взвешенный round-robin).

В рамках тестового задания основной фокус был на:

- корректной модели данных,
- учёте весов и лимитов,
- понятном и предсказуемом API.
