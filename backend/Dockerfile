FROM python:3.12-slim

WORKDIR /app
COPY backend/ /app/backend/
COPY frontend/ /app/frontend/
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

ENV HOST=0.0.0.0
ENV PORT=8000
EXPOSE 8000

CMD ["python", "backend/app.py"]
