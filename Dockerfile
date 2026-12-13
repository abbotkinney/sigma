FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home --uid 10001 sigma && mkdir -p /data && chown -R sigma:sigma /app /data
USER sigma
ENV SIGMA_DB_PATH=/data/sigma.db
EXPOSE 8000
CMD ["sh","-c","uvicorn sigma.api:app --host 0.0.0.0 --port $PORT"]
