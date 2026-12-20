# FlowView service (step 2): front, inference API and scheduler in one process, CPU only by default.
# With an NVIDIA card: docker-compose.gpu.yml (same image, the CUDA build of PyTorch).
# Build: docker build -t flowview .      Run: docker compose up      (see docs/palier-2.md)
# The service has no account system: publish the port on 127.0.0.1 only (docker run -p 127.0.0.1:5000:5000),
# as docker-compose.yml does, or set FLOWVIEW_PASSWORD before exposing it on a network.
FROM python:3.12-slim
# Links the image published on ghcr.io to this repository (and its Actions access).
LABEL org.opencontainers.image.source="https://github.com/Hierogifle/place-publique"

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    FLOWVIEW_HOST=0.0.0.0 FLOWVIEW_PORT=5000 FLOWVIEW_DATA=/data YOLO_CONFIG_DIR=/tmp/ultralytics
WORKDIR /srv

# OpenCV (pulled by ultralytics) needs these two system libraries
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# CPU build of PyTorch: about 10 times smaller than the CUDA build (cu128, set by docker-compose.gpu.yml)
ARG TORCH_BUILD=cpu
RUN pip install torch torchvision --index-url https://download.pytorch.org/whl/${TORCH_BUILD}
COPY requirements.txt requirements-ml.txt ./
RUN pip install -r requirements.txt ultralytics scipy

COPY flowview/ flowview/
COPY app/ app/
COPY configs/ configs/
COPY scripts/replay.py scripts/replay.py

# The detector weights (YOLO26s, ADR 0045) are fetched once, at build time, from the official Ultralytics release
RUN mkdir -p models && python -c "from ultralytics import YOLO; YOLO('models/yolo26s.pt')"
# Our own 3-class weights are never in the image: docker-compose.yml mounts the machine's models/ folder on /models.
# Without the file the link leads nowhere, and the service runs on the weights above (settings() in app/inference.py).
RUN ln -s /models/yolo26s-flowview.pt models/yolo26s-flowview.pt

RUN useradd --create-home flowview && mkdir -p /data && chown flowview /data
USER flowview
EXPOSE 5000
VOLUME ["/data"]
CMD ["python", "-m", "app"]
