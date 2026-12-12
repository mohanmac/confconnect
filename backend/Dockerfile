FROM python:3.12-slim

WORKDIR /app
COPY backend/ /app/backend/
COPY frontend/ /app/frontend/

ENV HOST=0.0.0.0
ENV PORT=8000
EXPOSE 8000

CMD ["python", "backend/app.py"]
