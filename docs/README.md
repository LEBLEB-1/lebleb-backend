


## Folder Structure
lebleb-backend/
│
├── config/
│   ├── settings/
│   │   ├── base.py
│   │   ├── development.py
│   │   └── production.py
│   ├── urls.py
│   └── asgi.py
│
├── apps/
│   ├── common/
│   ├── auth/
│   │   ├── accounts/
│   │   └── sellers/
│   ├── categories/
│   ├── locations/
│   ├── listings/
│   └── moderation/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── api/
│
├── docs/
├── requirements/
├── scripts/
├── .env.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── manage.py
└── README.md