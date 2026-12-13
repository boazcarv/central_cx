PY ?= python
export PYTHONPATH := src

.PHONY: instalar dados dados-alunos pipeline api painel prototipo testes tudo

instalar:
	$(PY) -m pip install -r requirements.txt

dados:        ## gera a base fictícia (data/raw) e o gabarito (data/gabarito)
	$(PY) -m central_cx.simulador --saida data

dados-alunos: ## usa os dados oficiais fictícios do pacote em data/alunos
	@echo "Pacote já disponível em data/alunos"

pipeline:     ## extrai, valida, treina, pontua e grava data/central_cx.duckdb
	$(PY) -m central_cx.pipeline

api:          ## API REST em http://localhost:8000/docs
	uvicorn central_cx.api:app --reload --port 8000

painel:       ## painel Streamlit em http://localhost:8501
	streamlit run dashboard/app.py

prototipo:    ## protótipo navegável estático em http://localhost:8080
	$(PY) -m central_cx.exportar_prototipo
	$(PY) -m http.server 8080 -d prototipo

testes:
	$(PY) -m pytest -q

tudo: dados pipeline testes
