# Build the web app, then serve it and the API from one Python image.
FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY web/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY api/ api/
COPY common/ common/
COPY overbooking/ overbooking/
COPY offers/ offers/
COPY call_centre/ call_centre/
COPY artifacts/ artifacts/
COPY train_all.py .
COPY --from=web /web/dist web/dist
EXPOSE 8008
CMD ["uvicorn", "api.server:app", "--host", "0.0.0.0", "--port", "8008"]
