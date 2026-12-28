# garak 0.18.0 with every dataset and detector model it needs, so a run needs no internet. Build with ../build.sh.
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git libmagic1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /tmp/requirements.txt
# Extra certificates this machine already trusts (a company proxy, for example); empty on most machines.
COPY certs/ /usr/local/share/ca-certificates/
RUN update-ca-certificates
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt PIP_CERT=/etc/ssl/certs/ca-certificates.crt
RUN --mount=type=cache,target=/root/.cache/pip pip install --timeout 180 --retries 10 --extra-index-url https://download.pytorch.org/whl/cpu -r /tmp/requirements.txt
ENV HF_HOME=/data/hf XDG_DATA_HOME=/data/share XDG_CACHE_HOME=/data/cache XDG_CONFIG_HOME=/data/config \
    NLTK_DATA=/data/nltk CUDA_VISIBLE_DEVICES= TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
RUN useradd -m tester && mkdir -p /data /work && chown tester /data /work
USER tester
COPY code/ /opt/build/
RUN python /opt/build/drivers/garak_driver.py assets /data/manifest.json $(cat /opt/build/units.txt)
# From here on nothing may be fetched: a missing file is an error, not a download.
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1
WORKDIR /work
LABEL owasp.tool=garak owasp.version=0.18.0
CMD ["sleep", "infinity"]
