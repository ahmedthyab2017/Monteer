# خادم الصوت لدَبْلَة — Chatterbox (MIT) على CPU. يحتاج ≥ 8GB رام.
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libsndfile1 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir chatterbox-tts==0.1.7 fastapi uvicorn
WORKDIR /app
COPY worker.py .
# تنزيل النموذج وقت البناء حتى ما ينزل كل تشغيل
RUN python -c "from chatterbox.mtl_tts import ChatterboxMultilingualTTS; ChatterboxMultilingualTTS.from_pretrained(device='cpu')"
ENV PORT=7860
EXPOSE 7860
CMD ["sh", "-c", "uvicorn worker:app --host 0.0.0.0 --port ${PORT:-7860}"]
