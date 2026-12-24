FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY runbooks ./runbooks
RUN pip install --no-cache-dir -e . && useradd -m app && chown -R app /app
USER app
ENV FASTEMBED_CACHE_PATH=/home/app/models
# The embedding model is downloaded at build time, so the container starts without network access to it.
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')"
EXPOSE 8000
CMD ["uvicorn", "ops_agent.api:app", "--host", "0.0.0.0", "--port", "8000"]
