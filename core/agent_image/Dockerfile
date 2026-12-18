# Agent kutusu: Python 3.12 + Node (app hattının JavaScript testleri için).
# İş akışı bunu her çalıştırmada "mycel-agent:latest" olarak kurar; kutu internetsiz çalışır.
FROM python:3.12-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends nodejs \
 && rm -rf /var/lib/apt/lists/*
