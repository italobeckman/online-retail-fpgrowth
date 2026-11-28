# Guia Completo do Sistema e Manual de Uso do Portal — Online Retail (FP-Growth)

Este documento explica **todas as etapas do sistema** de mineração de regras de associação e recomendação de produtos (do dado bruto à inferência em produção) e traz um **manual prático de utilização do portal web com prints**, baseado na implementação do **Grupo 2** sobre o dataset **Online Retail (UCI)**.

---

## 1. Visão Geral e Arquitetura

O sistema é dividido em dois grandes ciclos:

1. **Pipeline Offline (Treinamento e Análise):** lê o histórico de transações brutas, limpa inconsistências, agrupa pedidos em cestas de compras, aplica o algoritmo **FP-Growth** para extrair regras de associação e exporta artefatos leves em `models/`.
2. **Aplicação Online (Portal Web + API REST):** o servidor **FastAPI** carrega apenas os artefatos pré-minerados de `models/` na inicialização e serve tanto os endpoints REST quanto a interface web interativa (**Recomendador** e **Dashboard de Regras**).

```mermaid
flowchart TD
    A["Dataset Bruto<br/>data/raw/Online Retail.xlsx (541.909 linhas)"] --> B["1. Pré-processamento<br/>src/preprocess.py"]
    B --> C["Cestas Limpas (UK)<br/>data/processed/baskets.parquet (16.431 cestas)"]
    C --> D["2. Análise Exploratória (EDA)<br/>src/eda.py"]
    D --> E["Gráficos Exploratórios<br/>relatorio/figures/eda_*.png"]
    C --> F["3. Mineração FP-Growth & Benchmark<br/>src/mine_rules.py"]
    F --> G["Artefatos de Produção<br/>models/rules.parquet, items.json,<br/>top_items.json, mining_metrics.json"]
    G --> H["4. Motor de Recomendação<br/>src/recommender.py"]
    H --> I["5. Backend FastAPI<br/>app/main.py"]
    I --> J["6. Portal Web<br/>app/templates/index.html + app/static/app.js"]
```

---

## 2. Como Funcionam Todas as Etapas do Sistema

### Etapa 1 — Carregamento e Diagnóstico do Dataset Bruto (`src/preprocess.py`)

A função `load_raw_dataset()` lê a planilha `data/raw/Online Retail.xlsx` (convertendo `InvoiceNo` e `StockCode` para `str`) e salva um cache em `data/processed/online_retail_raw.parquet` para acelerar reexecuções.

O dataset bruto possui **541.909 registros**, **25.900 notas fiscais distintas**, **4.070 códigos de produto** e transações em **38 países** (entre 01/12/2010 e 09/12/2011). Cada linha representa um item dentro de um pedido (`InvoiceNo`).

---

### Etapa 2 — Limpeza, Construção de Cestas e One-Hot Encoding (`src/preprocess.py`)

A limpeza é executada em `clean_transactions()` seguindo seis filtros sequenciais:

1. **Remoção de cancelamentos:** descarta linhas cujo `InvoiceNo` começa com `"C"` (notas canceladas).
2. **Filtro de quantidade e preço válidos:** mantém apenas `Quantity > 0` e `UnitPrice > 0`.
3. **Limpeza e padronização de descrições:** remove `Description` nula/vazia, aplica `.strip()`, converte para maiúsculas (`.upper()`) e colapsa espaços múltiplos em um único espaço.
4. **Exclusão de códigos não-produto (`NON_PRODUCT_CODES`):** remove lançamentos administrativos, fretes, amostras e taxas (`POST`, `D`, `M`, `DOT`, `BANK CHARGES`, `AMAZONFEE`, `CRUK`, `S`, `C2`, `B`, `PADS`).
5. **Deduplicação exata:** remove linhas idênticas com `drop_duplicates()`.
6. **Filtragem geográfica:** restringe para `Country == "United Kingdom"` (que concentra ~91,43% das transações brutas), evitando misturar padrões de consumo e fretes de mercados distintos.

Em seguida, `build_baskets()` transforma as linhas em **cestas transacionais**:

- Agrupa por `InvoiceNo`, gerando uma lista ordenada de descrições únicas por nota fiscal.
- Calcula em quantas notas fiscais cada item aparece e mantém apenas itens presentes em **pelo menos 20 notas** (`min_item_freq = 20`).
- Descarta cestas com menos de **2 itens** (`min_basket_size = 2`), já que compras unitárias não geram associações entre produtos.
- Salva `data/processed/transactions_clean.parquet` e `data/processed/baskets.parquet`.

Por fim, `encode_baskets()` usa `TransactionEncoder` (`mlxtend`) para transformar a lista de cestas em uma **matriz booleana esparsa** (`16.431 cestas × 2.811 itens`).

| Etapa do Pipeline | Volume Resultante |
|---|---|
| Dataset bruto (`Online Retail.xlsx`) | 541.909 linhas |
| Após remoção de cancelamentos (`InvoiceNo` com `C`) | 532.621 linhas |
| Após filtro `Quantity > 0` e `UnitPrice > 0` | 530.104 linhas |
| Após exclusão de códigos não-produto | 527.789 linhas |
| Após remoção de duplicatas exatas | 522.568 linhas |
| Após filtro para `United Kingdom` | 478.902 linhas (17.901 notas) |
| Itens distintos mantidos (`freq >= 20`) | 2.811 itens (de 3.979) |
| **Cestas finais (`tamanho >= 2`)** | **16.431 cestas** (média de 28,22 itens) |

---

### Etapa 3 — Análise Exploratória de Dados (`src/eda.py`)

A função `generate_eda_report()` lê os Parquets gerados e produz quatro gráficos de diagnóstico em `relatorio/figures/`:

1. **Concentração geográfica (`eda_countries.png`):** confirma que o Reino Unido domina amplamente a base de notas fiscais, justificando a filtragem para um único mercado.
2. **Produtos mais frequentes (`eda_top20_items.png`):** mostra os 20 itens presentes em mais cestas do Reino Unido (liderados por *WHITE HANGING HEART T-LIGHT HOLDER* e *JUMBO BAG RED RETROSPOT*).
3. **Tamanho das cestas (`eda_basket_size_hist.png`):** evidencia a distribuição assimétrica do número de itens distintos por pedido (mediana de 16 e média de 28,22 itens).
4. **Coocorrência dos Top 15 itens (`eda_cooccurrence_heatmap.png`):** revela pares comprados juntos com alta frequência (como variações de *JUMBO BAG* e *LUNCH BAG*).

| Países por Notas Fiscais | Top 20 Itens Mais Frequentes |
|---|---|
| ![Top 10 Países](relatorio/figures/eda_countries.png) | ![Top 20 Itens](relatorio/figures/eda_top20_items.png) |

| Distribuição do Tamanho das Cestas | Matriz de Coocorrência (Top 15) |
|---|---|
| ![Tamanho das Cestas](relatorio/figures/eda_basket_size_hist.png) | ![Heatmap de Coocorrência](relatorio/figures/eda_cooccurrence_heatmap.png) |

---

### Etapa 4 — Mineração de Regras com FP-Growth (`src/mine_rules.py`)

O módulo `src/mine_rules.py` executa:

1. **Varredura de limiares e benchmark (`run_benchmark_and_sweep()`):** testa seis valores de `min_support` (`0.03`, `0.02`, `0.015`, `0.01`, `0.008`, `0.006`) com `min_confidence = 0.40` e `lift > 1.0`, comparando o tempo de execução entre `fpgrowth()` e `apriori(..., low_memory=True)`.
2. **Mineração definitiva (`mine_and_export()`):** utiliza o algoritmo **FP-Growth** (que percorre a base apenas duas vezes para montar a árvore prefixada *FP-Tree* e extrair itemsets frequentes sem gerar candidatos explícitos) com os limiares escolhidos:
   - `min_support = 0.015` (1,5% das 16.431 cestas ≈ 246 pedidos)
   - `min_confidence = 0.40` (40%)
   - `min_lift > 1.0`
3. **Cálculo das métricas de qualidade:** para cada regra $A \Rightarrow B$, são armazenadas e ordenadas as métricas:
   - **Suporte:** $P(A \cup B)$ — frequência conjunta na base.
   - **Confiança:** $P(B \mid A)$ — probabilidade de levar $B$ dado que $A$ está no carrinho.
   - **Lift:** $\frac{P(B \mid A)}{P(B)}$ — quanto a presença de $A$ multiplica a chance de $B$ acima do acaso.
   - **Leverage:** $P(A \cup B) - P(A)P(B)$ — ganho absoluto de coocorrência em relação à independência.
   - **Conviction:** $\frac{1 - P(B)}{1 - \text{conf}(A \Rightarrow B)}$ — força direcional da implicação.
   - **Score de ranqueamento:** $\text{confidence} \times \text{lift}$.

Os resultados registrados em `models/mining_metrics.json` mostram o equilíbrio obtido em `min_support = 0.015`: **943 itemsets frequentes** e **496 regras úteis** envolvendo **134 itens distintos**.

| Impacto do Suporte Mínimo | Benchmark: FP-Growth vs Apriori |
|---|---|
| ![Varredura de Limiares](relatorio/figures/mining_threshold_sweep.png) | ![FP-Growth vs Apriori](relatorio/figures/mining_fpgrowth_vs_apriori.png) |

---

### Etapa 5 — Artefatos Exportados para Produção (`models/`)

Ao final de `src/mine_rules.py`, quatro arquivos são gravados em `models/` para que o servidor web funcione sem precisar da base bruta nem do `mlxtend`:

- `models/rules.parquet`: as **496 regras** mineradas com antecedentes, consequentes e todas as métricas.
- `models/items.json`: catálogo dos **2.811 itens frequentes** (nome, contagem, suporte e flag `in_rules` indicando se o item participa de alguma regra) usado pelo autocomplete.
- `models/top_items.json`: os **20 itens mais populares** usados como recomendação de fallback.
- `models/mining_metrics.json`: resumo da mineração (quantidade de cestas, limiares e tabela da varredura).

---

### Etapa 6 — Motor de Recomendação (`src/recommender.py`)

A classe `RuleRecommender` carrega os arquivos de `models/` uma única vez em memória (`RuleRecord`) e executa duas operações principais:

1. **Inferência no carrinho (`recommend(cart_items, top_n)`):**
   - Normaliza os itens recebidos (`strip().upper()`) para formar o conjunto do carrinho $C$.
   - Percorre as 496 regras e seleciona apenas aquelas em que:
     - Todos os antecedentes já estão no carrinho ($\text{antecedents} \subseteq C$), e
     - Os consequentes ainda não estão completamente no carrinho ($\text{consequents} \not\subseteq C$).
   - Para cada item candidato que aparece nos consequentes (e ainda não está em $C$), mantém a melhor regra pelo critério de desempate `(score, confidence, lift, support)` onde `score = confidence * lift`.
   - Ordena os candidatos encontrados do maior para o menor `score` e pega até `top_n` itens (`source: "rule"`).
   - **Fallback por popularidade:** se nenhuma regra casar com o carrinho (ou se as regras gerarem menos que `top_n` recomendações), completa as vagas restantes com os itens de `models/top_items.json` que ainda não estão no carrinho nem na lista recomendada (`source: "fallback"`).

2. **Filtragem analítica (`filter_rules(item, min_lift, min_conf, sort_by, limit)`):**
   - Filtra as regras por substring do nome do produto (em antecedentes ou consequentes), `lift >= min_lift` e `confidence >= min_conf`.
   - Ordena por `lift`, `confidence`, `support` ou `score` e retorna até `limit` regras para o dashboard.

---

### Etapa 7 — API FastAPI e Empacotamento Docker (`app/main.py` e `Dockerfile`)

O backend em `app/main.py` usa o hook `lifespan` do FastAPI para instanciar `RuleRecommender()` no boot e expõe:

| Método | Rota | Finalidade |
|---|---|---|
| `GET` | `/` | Serve a página web (`app/templates/index.html`) |
| `GET` | `/health` | Retorna status, quantidade de regras (`496`) e itens (`2811`) carregados |
| `GET` | `/api/items?q=&limit=3000` | Lista e filtra os 2.811 itens do catálogo para o autocomplete |
| `POST` | `/api/recommend` | Recebe `{"items": [...], "top_n": 5}` e retorna recomendações + regras justificadoras |
| `GET` | `/api/rules?item=&min_lift=&min_conf=&sort=&limit=` | Retorna regras filtradas e resumo das métricas para o dashboard |

No `Dockerfile`, a imagem parte de `python:3.12-slim`, copia apenas `requirements.txt` (`fastapi`, `uvicorn`, `pandas`, `pyarrow`), `src/`, `app/` e `models/`, e inicia o `uvicorn` na porta `$PORT` (padrão `8000`), mantendo o container enxuto sem `Online Retail.xlsx` nem `mlxtend`.

---

## 3. Como Executar e Acessar o Portal

### Opção A — Execução Local (Python)

Se quiser rodar também o pipeline de preparação/mineração antes de subir o servidor:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

# Opcional (caso queira regenerar os dados processados e modelos):
python -m src.preprocess
python -m src.eda
python -m src.mine_rules

# Subir o portal web
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Opção B — Execução via Docker

```bash
docker build -t online-retail-fpgrowth:1.0 .
docker run -d --name fpgrowth-app -p 8000:8000 online-retail-fpgrowth:1.0
```

Após iniciar por qualquer uma das opções, abra no navegador:

- **Portal Web:** `http://localhost:8000`
- **Documentação interativa da API (Swagger):** `http://localhost:8000/docs`
- **Health check:** `http://localhost:8000/health`

*(Para abrir o portal diretamente na aba do dashboard, acesse `http://localhost:8000/?tab=dashboard` ou `http://localhost:8000/#dashboard`.)*

---

## 4. Como Utilizar o Portal (Com Prints)

Ao acessar `http://localhost:8000`, o cabeçalho superior permanece fixo em todas as telas e exibe:

- **Identificação:** `Online Retail / FP-Growth · Grupo 2`
- **Seletor de abas:** **Recomendador** e **Dashboard de Regras**
- **Status do modelo carregado (canto direito):** `496 regras · 2.811 itens`

---

### 4.1 Aba "Recomendador" (Simulação de Carrinho e Inferência)

Esta aba permite montar um carrinho de compras e visualizar em tempo real quais produtos são recomendados pelas regras FP-Growth e quais entram por fallback de popularidade.

![Aba Recomendador do Portal](relatorio/figures/app_recommender.png)

#### Passo a passo na coluna esquerda (**Carrinho**)

1. **Buscar e adicionar produtos (Autocomplete):**
   - Digite parte do nome de um produto no campo **Buscar produto no catálogo…** (por exemplo, `TEACUP` ou `JUMBO`).
   - A lista suspensa exibe até **15 correspondências** do catálogo, mostrando ao lado de cada item:
     - `com regra` (o item participa de alguma das 496 regras mineradas) ou `popular` (está no catálogo frequente, mas sem regra forte nos limiares atuais);
     - a quantidade total de cestas em que o item aparece.
   - Navegue com as setas `↑` / `↓` e pressione `Enter` (ou clique no item) para adicionar ao carrinho, ou digite o nome e clique em **Adicionar**.

2. **Testar cenários prontos (Chips em "Cenários"):**
   Clique em qualquer botão de atalho para carregar carrinhos pré-configurados:
   - **Chá Regency:** carrega `GREEN REGENCY TEACUP AND SAUCER` (dispara 3 regras fortes da linha Regency e completa as outras 2 vagas com fallback).
   - **Sacolas & Lancheiras:** carrega `JUMBO BAG RED RETROSPOT` + `LUNCH BAG RED RETROSPOT` (exemplo de carrinho com múltiplos itens).
   - **Natal Escandinavo:** carrega `WOODEN STAR CHRISTMAS SCANDINAVIAN`.
   - **Fallback:** carrega `CAKE STAND LACE WHITE 2 TIER` (item sem regra ativa nos limiares, demonstrando o acionamento integral do fallback por popularidade).

3. **Gerenciar itens selecionados e limite:**
   - Em **ITENS SELECIONADOS**, cada produto aparece como uma pílula; clique no **`×`** ao lado do nome para removê-lo ou em **Limpar** para esvaziar o carrinho.
   - Em **Limite**, escolha quantas sugestões deseja receber (`3 itens`, `5 itens`, `8 itens` ou `10 itens`).
   - Toda alteração no carrinho já atualiza as recomendações automaticamente; o botão **Recomendar** também pode ser clicado a qualquer momento para reconsultar a API.

#### Leitura da coluna direita (**Recomendações**)

- **Badge de status no topo:**
  - Verde (`3 por regra`, como no print acima): indica quantos candidatos vieram por regras FP-Growth casadas com o carrinho.
  - Amarelo/laranja (`Fallback por popularidade`): aparece quando nenhuma regra foi ativada para o carrinho atual.
- **Cards de recomendação (`01`, `02`, ...):**
  - **Origem `Regra FP-Growth`:** mostra o nome do produto sugerido, a regra exata que justificou a recomendação (`{ANTECEDENTE} → {CONSEQUENTE}`) e suas métricas (**Suporte**, **Confiança**, **Lift** e **Score**).
  - **Origem `Popularidade`:** aparece para completar até o limite escolhido (ou quando não há regra ativa), exibindo a justificativa global no Reino Unido com **Ocorrências** e **Suporte**.
- **Simulação encadeada (`+ Carrinho`):**
  - Clique em **`+ Carrinho`** à direita de qualquer sugestão para movê-la para o carrinho atual e recalcular novas recomendações combinadas (por exemplo, regras com dois antecedentes).

---

### 4.2 Aba "Dashboard de Regras" (Exploração Analítica)

Clique em **Dashboard de Regras** na barra superior para inspecionar todas as 496 regras mineradas por meio de KPIs, filtros, gráficos interativos (Chart.js) e tabela completa.

![Aba Dashboard de Regras do Portal](relatorio/figures/app_dashboard.png)

#### Elementos disponíveis no Dashboard

1. **Faixa de KPIs (topo):**
   Resume os números globais do modelo carregado:
   - **Regras Mineradas:** `496`
   - **Cestas (Reino Unido):** `16.431`
   - **Suporte Mínimo:** `1.50%`
   - **Confiança Mínima:** `40.00%`

2. **Painel de Filtros Dinâmicos:**
   Todos os filtros atualizam simultaneamente os dois gráficos e a tabela abaixo:
   - **Filtrar produto:** digite qualquer palavra-chave (ex.: `TEACUP`, `JUMBO`, `CHRISTMAS`) para manter apenas regras que tenham aquele termo no antecedente ou no consequente.
   - **Lift mínimo:** controle deslizante de `1.0` a `30.0` (passo `0.5`).
   - **Confiança mínima:** controle deslizante de `40%` a `95%` (passo `5%`).
   - **Ordenação:** ordene por **Lift**, **Confiança**, **Suporte** ou **Score (Conf × Lift)**.
   - **Exibir:** limite máximo de regras retornadas na tela (`50`, `150`, `300` ou `500`).

3. **Gráficos Interativos (Chart.js):**
   - **Suporte × Confiança (à esquerda):** gráfico de dispersão onde cada ponto representa uma regra. As cores indicam a faixa de **Lift**:
     - **Cinza:** `Lift < 5`
     - **Verde-azulado:** `5 <= Lift < 10`
     - **Âmbar/laranja:** `10 <= Lift < 20`
     - **Carmesim/vermelho:** `Lift >= 20`
     - Passe o mouse sobre qualquer ponto para ver a regra completa e os valores exatos de Suporte, Confiança e Lift.
   - **Top 10 por Lift (à direita):** gráfico de barras horizontais exibindo as 10 regras com maior Lift dentro do filtro ativo; o tooltip exibe a regra inteira sem truncamento.

4. **Tabela "Regras de Associação" (rodapé):**
   Mostra o contador de regras exibidas (ex.: `300 regra(s)`) e lista cada regra com **Antecedente**, **Consequente**, **Suporte**, **Confiança**, **Lift**, **Leverage** e **Conviction** (exibindo `∞` caso conviction seja infinita).

---

## 5. Exemplos de Uso Direto via API (`curl`)

Caso queira integrar o recomendador com outro sistema sem usar a interface web:

```bash
# 1. Verificar saúde do serviço
curl http://localhost:8000/health

# 2. Buscar itens no catálogo para autocomplete
curl "http://localhost:8000/api/items?q=TEACUP&limit=5"

# 3. Solicitar recomendações para um carrinho
curl -X POST http://localhost:8000/api/recommend \
  -H "Content-Type: application/json" \
  -d '{"items": ["GREEN REGENCY TEACUP AND SAUCER"], "top_n": 5}'

# 4. Consultar regras filtradas
curl "http://localhost:8000/api/rules?item=TEACUP&min_lift=10&min_conf=0.6&sort=lift&limit=10"
```
