# One image for api, workers and beat (design.md §8). Build context: repo root.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/data/hf

# LibreOffice (DOC/DOCX/PPT/PPTX → PDF) and fonts so converted pages match the originals (design.md §3.2).
RUN apt-get update && apt-get install -y --no-install-recommends \
        libreoffice-core libreoffice-writer libreoffice-impress \
        fonts-liberation fonts-crosextra-carlito fonts-crosextra-caladea fonts-dejavu \
        libgl1 libglib2.0-0 curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# CPU-only PyTorch first, so the heavy CUDA wheels are never pulled. torch and torchvision must come
# from the same index in one resolve: Docling needs torchvision, and a PyPI torchvision built for a
# different torch breaks `import transformers` ("operator torchvision::nms does not exist").
RUN pip install --index-url https://download.pytorch.org/whl/cpu "torch>=2.4" torchvision

# Install the dependencies only; the code lives in /app/app (mounted in dev).
COPY backend/pyproject.toml /app/pyproject.toml
RUN python -c "import tomllib; d=tomllib.load(open('pyproject.toml','rb'))['project']; \
print('\n'.join(d['dependencies'] + d['optional-dependencies']['s3']))" > /tmp/requirements.txt \
    && pip install -r /tmp/requirements.txt
ENV PYTHONPATH=/app

COPY backend/alembic.ini /app/alembic.ini
COPY backend/alembic /app/alembic
COPY backend/app /app/app
COPY config /config

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
