FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PORT=8080
WORKDIR /app
COPY cowsay_ng.py .
COPY packs ./packs
RUN useradd -m app
USER app
EXPOSE 8080
CMD python cowsay_ng.py --serve
