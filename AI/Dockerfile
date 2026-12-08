FROM python:3.11-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY requirements.txt .
# Install the CPU wheel before resolving the remaining dependencies.
RUN pip install --no-cache-dir torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir -r requirements.txt \
    && pip check \
    && python -c "import torch; assert torch.version.cuda is None, 'CPU-only PyTorch required'"
COPY . .
HEALTHCHECK --interval=10s --timeout=5s --start-period=5m --retries=3 CMD python healthcheck.py
CMD ["python", "main.py"]
