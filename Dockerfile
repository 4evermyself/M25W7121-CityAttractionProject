FROM python:3.12-slim

WORKDIR /app

# Install dependencies
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

# Copy backend files
COPY backend/ /app/backend/

# Copy frontend files
COPY frontend/ /app/frontend/

# Set working directory
WORKDIR /app/backend

# Expose application port
EXPOSE 8000

# Start application with Gunicorn
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:${PORT:-8000} --workers 2 --threads 4 --timeout 120 app:app"]
