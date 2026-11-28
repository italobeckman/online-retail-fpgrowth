# Recomendador Online Retail — FP-Growth (Grupo 2)

Aplicação de mineração de regras de associação com **FP-Growth** sobre o dataset **Online Retail (UCI)**, disponibilizada via API REST (**FastAPI**) + interface web (Recomendador de Carrinho e Dashboard de Regras com Chart.js) empacotada em **Docker**.

**Integrantes (Grupo 2):** Matheus, Ítalo, Alêcson e Gustavo.

## Links de Entrega

- **Aplicação na Nuvem (Render):** https://online-retail-fpgrowth-1-0.onrender.com/
- **Docker Hub:** https://hub.docker.com/r/italobckk/online-retail-fpgrowth (`italobckk/online-retail-fpgrowth:1.0`)
- **Repositório (GitHub):** https://github.com/italobeckman/online-retail-fpgrowth

---

## Estrutura do Projeto

```text
atv15/
├── data/
│   ├── raw/                  # Online Retail.xlsx (fora do git e da imagem Docker)
│   └── processed/            # Cestas e transações limpas em Parquet (fora da imagem)
├── notebooks/
│   ├── 01_eda.ipynb          # Análise exploratória e diagnóstico de qualidade
│   └── 02_fpgrowth.ipynb     # Ajuste de limiares, benchmark vs Apriori e regras
├── src/
│   ├── preprocess.py         # Limpeza, filtragem (UK), cestas e one-hot esparso
│   ├── eda.py                # Geração dos gráficos exploratórios
│   ├── mine_rules.py         # Mineração FP-Growth e exportação em models/
│   └── recommender.py        # Motor de recomendação por regras + fallback
├── app/
│   ├── main.py               # Backend FastAPI
│   ├── templates/index.html  # Frontend (Carrinho/Recomendação + Dashboard)
│   └── static/               # CSS e JavaScript (autocomplete + Chart.js)
├── models/
│   ├── rules.parquet         # 496 regras mineradas (suporte >= 0,015, conf >= 0,40, lift > 1)
│   ├── items.json            # 2.811 itens frequentes para autocomplete
│   ├── top_items.json        # Top 20 itens populares para fallback
│   └── mining_metrics.json   # Métricas da varredura e benchmark
├── tests/
│   └── test_app.py           # Testes automatizados da API e do recomendador
├── relatorio/
│   ├── relatorio.tex         # Fonte LaTeX do relatório técnico
│   └── relatorio.pdf         # Relatório técnico final
├── Dockerfile
├── .dockerignore
├── requirements.txt          # Dependências enxutas de inferência (sem mlxtend)
└── requirements-dev.txt      # Dependências completas para EDA, treino e testes
```

---

## Execução Local (Desenvolvimento e Treino)

### 1. Ambiente virtual e dependências

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

### 2. Baixar o dataset e executar o pipeline offline

Baixe o dataset [Online Retail (UCI)](https://archive.ics.uci.edu/static/public/352/online+retail.zip) e extraia `Online Retail.xlsx` em `data/raw/`. Em seguida:

```bash
# Pré-processamento (gera data/processed/*.parquet)
python -m src.preprocess

# Gráficos da análise exploratória (salva em relatorio/figures/)
python -m src.eda

# Mineração FP-Growth, benchmark vs Apriori e exportação dos artefatos em models/
python -m src.mine_rules
```

### 3. Subir a aplicação FastAPI localmente

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Acesse `http://localhost:8000` no navegador.

### 4. Rodar os testes automatizados

```bash
pytest -v
```

---

## Endpoints da API

| Método | Rota | Descrição |
|---|---|---|
| `GET` | `/` | Interface web com abas **Carrinho & Recomendação** e **Dashboard de Regras** |
| `GET` | `/health` | Health check para o Render (`status`, `rules_loaded`, `items_loaded`) |
| `GET` | `/api/items?q=&limit=3000` | Lista de itens do catálogo para autocomplete |
| `POST` | `/api/recommend` | Recebe `{"items": [...], "top_n": 5}` e retorna recomendações + regras justificadoras |
| `GET` | `/api/rules?item=&min_lift=&min_conf=&sort=&limit=` | Regras filtradas para o dashboard |

Exemplo de requisição de inferência:

```bash
curl -X POST http://localhost:8000/api/recommend \
  -H "Content-Type: application/json" \
  -d '{"items": ["GREEN REGENCY TEACUP AND SAUCER"], "top_n": 5}'
```

---

## Docker e Publicação no Docker Hub

A imagem utiliza `python:3.12-slim` e instala apenas as dependências de produção (`fastapi`, `uvicorn`, `pandas`, `pyarrow`), carregando os artefatos pré-treinados de `models/` diretamente em memória.

```bash
# Build da imagem
docker build -t italobckk/online-retail-fpgrowth:1.0 .

# Teste local do container
docker run -d --name fpgrowth-app -p 8000:8000 italobckk/online-retail-fpgrowth:1.0
curl http://localhost:8000/health

# Publicação no Docker Hub
docker login
docker push italobckk/online-retail-fpgrowth:1.0
```

## Deploy no Render

1. No painel do Render, crie um novo **Web Service** escolhendo **Deploy an existing image from a registry**.
2. Informe a URL da imagem publicada no Docker Hub (`italobckk/online-retail-fpgrowth:1.0`).
3. O Render injeta automaticamente a variável de ambiente `$PORT`, já utilizada no `CMD` do `Dockerfile`.
4. Configure o **Health Check Path** como `/health`.
