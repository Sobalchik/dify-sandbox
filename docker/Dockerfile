FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*
COPY dependencies/python-requirements.txt /requirements.txt
RUN pip install --no-cache-dir -r /requirements.txt
USER 65534:65534
WORKDIR /tmp
