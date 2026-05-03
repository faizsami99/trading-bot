FROM python:3.11-slim

WORKDIR /app
COPY . .

RUN pip install --no-cache-dir -r requirements.txt

# Use dynamic port
CMD ["sh", "-c", "gunicorn app:app --bind 0.0.0.0:$PORT"]