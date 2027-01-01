# Runs the project check (check.sh) with the same Spark, Java and Python as the cluster.
# Build context: the repo root. Keep the base image equal to docker/Dockerfile.
FROM apache/spark:4.1.4-scala2.13-java17-python3-ubuntu

USER root
COPY requirements-dev.txt /tmp/requirements-dev.txt
RUN python3 -m pip install --no-cache-dir -r /tmp/requirements-dev.txt \
    && install -d -o spark -g spark /home/spark /repo \
    && ln -s /opt/spark/python/lib/py4j-*-src.zip /opt/py4j.zip

ENV HOME=/home/spark \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/opt/spark/python:/opt/py4j.zip \
    PYRIGHT_PYTHON_IGNORE_WARNINGS=1

USER spark
# pyright downloads Node and itself on first use: do it now, not on every check.
RUN pyright --version

WORKDIR /repo
ENTRYPOINT []
