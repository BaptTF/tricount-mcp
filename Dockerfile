FROM python:3.13-slim@sha256:168d3a5d10f2152f8e8d77b6843ac82c22a846cfefeef7afdf9aa630404e82a7

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY tricount_client.py server.py ./

# PORT enables streamable HTTP on /mcp; the device session is written under $HOME.
ENV HOME=/data
RUN mkdir /data && chown 65532:65532 /data
USER 65532:65532
CMD ["python", "server.py"]
