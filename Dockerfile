# One image for every Python service: batch job, streaming job, producer, app.
# Spark runs in local mode inside the container (local[N] cores), so no separate Spark cluster is needed.
FROM python:3.13-slim-trixie

RUN apt-get update \
    && apt-get install -y --no-install-recommends openjdk-21-jre-headless curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Download the Spark-Kafka connector at build time, so the stream starts without internet.
RUN SPARK_LOCAL_IP=127.0.0.1 python -c "from pyspark.sql import SparkSession as S; S.builder.master('local[1]').config('spark.jars.packages','org.apache.spark:spark-sql-kafka-0-10_2.13:4.3.0').getOrCreate().stop()"
COPY . .
ENV PYTHONPATH=/app
