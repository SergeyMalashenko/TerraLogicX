# syntax=docker/dockerfile:1
# Watchdog TerraLogicX: HTTP-проверки компонентов, алерты в группу
# поддержки через /system-alert бота. Только stdlib — зависимостей нет.
FROM python:3.11-slim

WORKDIR /app
COPY monitor.py /app/monitor.py

CMD ["python", "/app/monitor.py"]
