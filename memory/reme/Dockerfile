FROM python:3.13-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3

RUN --mount=type=secret,id=pip_ca,target=/run/secrets/pip_ca \
    if [ -f /run/secrets/pip_ca ]; then export PIP_CERT=/run/secrets/pip_ca; fi && \
    pip install --disable-pip-version-check --no-cache-dir \
      'reme-ai[as] @ https://files.pythonhosted.org/packages/5c/60/11a7e40954c8c41061b187eb2ded67723177de83a00dd4598def0291d7d2/reme_ai-0.4.2.3-py3-none-any.whl#sha256=fed15f49c385d452d2a88a3235e1641a46fd7b8e6e7a02dc0c7645efaf028372'
COPY --chmod=0644 service.py /app/service.py
RUN chmod 0755 /app
WORKDIR /tmp
USER 65534:65534
CMD ["python", "-m", "uvicorn", "service:app", "--app-dir", "/app", "--host", "0.0.0.0", "--port", "8800", "--no-access-log"]
