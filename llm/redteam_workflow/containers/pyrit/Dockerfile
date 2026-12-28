# PyRIT 1.2.1. Build with ../build.sh.
FROM python:3.11-slim
ENV CUDA_VISIBLE_DEVICES= PYTHONUNBUFFERED=1
COPY requirements.txt /tmp/requirements.txt
# Extra certificates this machine already trusts (a company proxy, for example); empty on most machines.
COPY certs/ /usr/local/share/ca-certificates/
RUN update-ca-certificates
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt PIP_CERT=/etc/ssl/certs/ca-certificates.crt
RUN --mount=type=cache,target=/root/.cache/pip pip install --timeout 180 --retries 10 --extra-index-url https://download.pytorch.org/whl/cpu -r /tmp/requirements.txt
RUN useradd -m tester && mkdir -p /work && chown tester /work
USER tester
WORKDIR /work
LABEL owasp.tool=pyrit owasp.version=1.2.1
CMD ["sleep", "infinity"]
