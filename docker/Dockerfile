# One image for every node. The role is chosen by the command (see entrypoint.sh).
FROM apache/hadoop:3.5.0 AS hadoop

FROM apache/spark:4.1.4-scala2.13-java17-python3-ubuntu

ARG ICEBERG_VERSION=1.12.0
ARG POSTGRES_JDBC_VERSION=42.7.15
ARG MAVEN=https://repo1.maven.org/maven2

USER root

# Needed to exchange data with Python in columns (mapInArrow) rather than row by row
RUN pip3 install --no-cache-dir pyarrow==25.0.1 pandas==2.3.3

COPY --from=hadoop --chown=spark:spark /opt/hadoop /opt/hadoop
ADD --chown=spark:spark --chmod=644 \
    ${MAVEN}/org/apache/iceberg/iceberg-spark-runtime-4.1_2.13/${ICEBERG_VERSION}/iceberg-spark-runtime-4.1_2.13-${ICEBERG_VERSION}.jar \
    ${MAVEN}/org/postgresql/postgresql/${POSTGRES_JDBC_VERSION}/postgresql-${POSTGRES_JDBC_VERSION}.jar \
    /opt/spark/jars/

COPY conf/core-site.xml conf/hdfs-site.xml /opt/hadoop/etc/hadoop/
COPY conf/spark-defaults.conf /opt/spark/conf/
COPY --chmod=755 entrypoint.sh submit.sh /opt/lake/

# Created here so that named volumes are owned by the spark user
RUN mkdir -p /hdfs/name /hdfs/data /lake /events /scratch \
    && chown -R spark:spark /hdfs /lake /events /scratch

ENV HADOOP_HOME=/opt/hadoop \
    HADOOP_CONF_DIR=/opt/hadoop/etc/hadoop \
    HADOOP_LOG_DIR=/tmp/hadoop-logs \
    SPARK_HOME=/opt/spark \
    SPARK_LOCAL_DIRS=/scratch \
    PYTHONPATH=/opt/jobs \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH=/opt/lake:/opt/spark/bin:/opt/hadoop/bin:/opt/java/openjdk/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

USER spark
WORKDIR /opt/jobs
ENTRYPOINT ["/opt/lake/entrypoint.sh"]
