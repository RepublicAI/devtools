FROM python:3.10-slim

WORKDIR /app

# Install system dependencies for torch/transformers
RUN apt-get update && apt-get install -y \
    gcc \
    python3-dev \
    && rm -rf /var/lib/apt/lists/*

# Install AI dependencies
RUN pip install --no-cache-dir \
    torch>=2.0.0 \
    transformers>=4.30.0 \
    accelerate>=0.20.0

COPY inference.py .

# Environment variables - using GPT-2 as default (small, fast, no auth needed)
ENV MODEL_ID="gpt2"
ENV PROMPT="What is the future of decentralized AI?"
ENV MAX_NEW_TOKENS=256
ENV TEMPERATURE=0.7
ENV TOP_P=0.9

CMD ["python", "inference.py"]

