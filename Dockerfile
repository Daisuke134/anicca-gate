FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py engine.py gate_runner.py index.html ./
ENV HOST=0.0.0.0 GATE_PY=python
CMD ["python","app.py"]
