# MindSukh voice research service: Kintsugi DAM (Apache-2.0) on CPU, Mumbai.
# Shadow mode: called only for consented clips; the audio is scored in memory and never stored.
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 HF_HOME=/models/hf TRANSFORMERS_OFFLINE=0
RUN apt-get update && apt-get install -y --no-install-recommends libsndfile1 git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.7.1 torchaudio==2.7.1 \
 && pip install --no-cache-dir -r requirements.txt
# Bake the model into the image at build time (Cloud Build has internet; the running service doesn't need it):
# DAM code + 736 MB checkpoint, and the Whisper-small.en feature extractor it uses.
RUN python -c "from huggingface_hub import snapshot_download as s; s('KintsugiHealth/dam', local_dir='/models/dam'); s('openai/whisper-small.en', allow_patterns=['*.json','*.txt'])"
ENV TRANSFORMERS_OFFLINE=1 HF_HUB_OFFLINE=1
COPY service.py .
CMD exec uvicorn service:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1
