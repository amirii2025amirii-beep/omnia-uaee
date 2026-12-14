FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY cloud /app/cloud
RUN useradd --system --uid 10001 --no-create-home jarvis && mkdir -p /var/lib/jarvis && chown -R jarvis:jarvis /var/lib/jarvis
USER 10001:10001
EXPOSE 8765
CMD ["python","-m","cloud.server"]
