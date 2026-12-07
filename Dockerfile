FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py engine.py gate_runner.py index.html ./
ENV HOST=0.0.0.0 PORT=7860 GATE_PY=python GATE_MAX_N=16 GATE_MAX_ROUNDS=3 GATE_MAX_SEEDS=1 GATE_MAX_DRAFTS=5 GATE_PARALLEL=1
CMD ["python","app.py"]
