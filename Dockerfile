FROM python:3.11-slim
WORKDIR /app
COPY app.py engine.py gate_runner.py index.html ./
ENV HOST=0.0.0.0 PORT=7860 GATE_PY=python GATE_MAX_N=24 GATE_MAX_ROUNDS=3 GATE_MAX_SEEDS=3 GATE_MAX_DRAFTS=8
CMD ["python","app.py"]
