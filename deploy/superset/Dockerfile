# Superset for KN: the pinned official image, the PostgreSQL driver and the compiled Ukrainian catalog.
# The official image has no driver, and its catalogs are only sources, so it shows English in every
# language. The digest must match deploy/versions.yaml (tests/deploy/test_compose.py).
FROM docker.io/apache/superset:6.1.0@sha256:16b50bbef6648912a79e3293d418fefa743ce555d36c5af6b85d859119ed7f88

USER root
COPY requirements.txt /tmp/requirements.txt
RUN uv pip install --python /app/.venv/bin/python --no-cache --require-hashes --only-binary :all: \
        -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt
COPY catalog.py uk.po /app/kn/
RUN python /app/kn/catalog.py /app/superset/translations /app/kn/uk.po
COPY bootstrap.py verify.py /app/kn/
COPY superset_config.py uk_formats.json /app/pythonpath/
USER superset
