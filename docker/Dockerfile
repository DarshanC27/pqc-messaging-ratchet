# The one image for everything: tests, experiments and the live demo.
FROM python:3.13-slim@sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f

COPY requirements.txt /tmp/requirements.txt

# On a network that inspects web traffic, run.py can pass an extra root certificate as a build secret.
# It is used for this one download and never stored in the image.
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -f /run/secrets/extra_ca ]; then \
        cat /etc/ssl/certs/ca-certificates.crt /run/secrets/extra_ca > /tmp/ca.pem; export PIP_CERT=/tmp/ca.pem; \
    fi; \
    pip install --no-cache-dir --no-deps --disable-pip-version-check --root-user-action=ignore \
        --require-hashes --only-binary=:all: -r /tmp/requirements.txt \
    && rm -f /tmp/ca.pem /tmp/requirements.txt

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/work OPENBLAS_NUM_THREADS=1
WORKDIR /work
