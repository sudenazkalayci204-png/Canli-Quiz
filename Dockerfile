FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 5018
CMD ["gunicorn", "-b", "0.0.0.0:5018", "--workers", "1", "--threads", "4", "app:app"]
