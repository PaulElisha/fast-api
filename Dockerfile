FROM python:3.15-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Adjust "main:app" to match your entry file and app variable
CMD ["fastapi", "dev", "main.py", "--host", "0.0.0.0", "--port", "8000"]

