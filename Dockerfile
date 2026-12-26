# Prepare data/ and models/ first (see README); they are copied into the image.
FROM node:24-slim AS web
WORKDIR /web
COPY web/package*.json ./
RUN npm ci
COPY web/ .
RUN npm run build

FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY sir/ sir/
COPY data/*.csv data/SOURCE.json data/
COPY models/ models/
COPY metrics.json .
COPY --from=web /web/dist web/dist
ENV HOST=0.0.0.0
EXPOSE 8000
CMD ["python", "-m", "sir.server"]
