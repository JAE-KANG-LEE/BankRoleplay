FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV BANKROLE_ENV=production DATA_DIR=/data PORT=8000
CMD ["sh","-c","python manage.py migrate --noinput && python manage.py collectstatic --noinput && exec gunicorn bankrole.wsgi --bind 0.0.0.0:${PORT} --workers 2 --timeout 75"]
