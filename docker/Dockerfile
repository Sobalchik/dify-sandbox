FROM python:3.13-slim-bookworm
RUN pip install --no-cache-dir Jinja2==3.1.6 MarkupSafe==3.0.4
COPY docker/render.py /render.py
USER 65534:65534
WORKDIR /tmp
