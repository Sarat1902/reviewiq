FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 REVIEWIQ_HOSTED=1 PORT=7860
COPY reviewiq_app/requirements-hosted.txt .
RUN pip install --no-cache-dir -r requirements-hosted.txt
COPY reviewiq_app/ .
EXPOSE 7860
CMD ["sh", "-c", "gunicorn -c gunicorn.conf.py wsgi:app"]
