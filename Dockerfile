# Build the TypeScript UI, then serve it and the API from one Python image.
FROM node:22-alpine AS web
WORKDIR /web
COPY ba-ml-cases/web/package.json ba-ml-cases/web/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY ba-ml-cases/web/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY ba-ml-cases/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY ba-ml-cases/ ./
COPY --from=web /web/dist ./web/dist
EXPOSE 8008
CMD ["uvicorn", "api.server:app", "--host", "0.0.0.0", "--port", "8008"]
