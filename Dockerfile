# --- ESTÁGIO 1: Motor de ML e Feature Store (Python + uv) ---
FROM python:3.14-slim AS ml-builder

# Instala o uv diretamente da imagem oficial
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /workspace

# Copia definição de dependências primeiro (aproveita cache do Docker)
COPY pyproject.toml uv.lock* ./
RUN uv sync --frozen --no-dev || uv sync --no-dev

# Copia dados brutos e scripts do pipeline
COPY data/ ./data/
COPY pipeline/ ./pipeline/

# Gera o snapshot e a timeline; duração varia com recursos e cache.
RUN mkdir -p app/data reports && uv run python -m pipeline.build_risk_engine


# --- ESTÁGIO 2: Build do Frontend (Next.js) ---
FROM node:22-slim AS web-builder

WORKDIR /app

# Copia manifests do frontend
COPY app/package*.json ./
RUN npm ci --no-audit --no-fund

# Copia código do Next.js e traz os JSONs gerados no Estágio 1
COPY app/ ./
COPY --from=ml-builder /workspace/app/data ./data

# Se o pipeline gerou arquivos em app/public/data, copie também:
# COPY --from=ml-builder /workspace/app/public/data ./public/data

ENV NEXT_TELEMETRY_DISABLED=1
RUN mkdir -p public && npm run build


# --- ESTÁGIO 3: Imagem Final de Produção ---
FROM node:22-slim AS runner

WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1

# Copia apenas o necessário para rodar o Next.js
COPY --from=web-builder /app/package*.json ./
COPY --from=web-builder /app/.next ./.next
COPY --from=web-builder /app/public ./public
COPY --from=web-builder /app/node_modules ./node_modules
COPY --from=web-builder /app/data ./data

EXPOSE 3000
CMD ["npm", "run", "start"]