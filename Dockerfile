FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY vetscribe ./vetscribe
RUN pip install --no-cache-dir .
ENV VETSCRIBE_DB=/data/vetscribe.db
VOLUME /data
EXPOSE 8000
CMD ["uvicorn", "vetscribe.app:app", "--host", "0.0.0.0", "--port", "8000"]
