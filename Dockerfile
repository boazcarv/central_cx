FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PYTHONPATH=/app/src CX_HOME=/app
# Gera a base fictícia e roda o pipeline na construção da imagem (troque por volume com a base real)
RUN python -m central_cx.simulador --saida data && python -m central_cx.pipeline
EXPOSE 8000 8501
