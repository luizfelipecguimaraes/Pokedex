# Pokédex

## Ambiente de desenvolvimento com Docker Compose

Com o Docker Desktop em execução no modo de contêineres Linux, abra o CMD na raiz do repositório (`Code`), onde está o arquivo `compose.yaml`.

## Ambiente de produção — validação local

Execute os comandos no CMD, na raiz do repositório, com o Docker Desktop em execução. O projeto Compose `pokedex-prod` usa rede e volume próprios. O Nginx serve o frontend em `127.0.0.1:8080` e encaminha as chamadas da API ao backend.

### Configurar e iniciar

Na primeira execução, crie `.env.prod` ao lado de `compose.prod.yaml`. Escolha uma senha exclusiva para esse ambiente e mantenha o arquivo fora do Git.

```text
POSTGRES_DB=pokedex_prod
POSTGRES_USER=pokedex_prod
POSTGRES_PASSWORD=SUBSTITUA_POR_UMA_SENHA_PROPRIA
```

Valide a configuração, inicie os serviços e aplique as migrações:

```cmd
docker compose --env-file .env.prod -f compose.prod.yaml config --quiet
docker compose --env-file .env.prod -f compose.prod.yaml up -d --build --wait
docker compose --env-file .env.prod -f compose.prod.yaml exec backend python -m alembic upgrade head
```

### Validar

```cmd
docker compose --env-file .env.prod -f compose.prod.yaml ps
docker compose --env-file .env.prod -f compose.prod.yaml exec backend python -m alembic current
curl.exe -i http://127.0.0.1:8080/api/ready
```

Confira se o banco aparece como `healthy` e se o Alembic mostra a revisão atual com `(head)`. Na primeira migração, o resultado é `0001 (head)`.

A chamada a `/api/ready` deve retornar HTTP `200` com `{"status":"ready"}`. Ela passa pelo Nginx e chega ao FastAPI, que executa `SELECT 1` no PostgreSQL. Abra a [aplicação local](http://127.0.0.1:8080/) e confira se **API da coleção** aparece como **Disponível**.

### Encerrar

```cmd
docker compose --env-file .env.prod -f compose.prod.yaml down
```

Esse comando encerra os serviços e preserva o volume do banco para a próxima execução.

### Configurar o ambiente

Na primeira execução, crie o arquivo `.env.dev` ao lado de `compose.yaml`. Substitua o valor de `POSTGRES_PASSWORD` por uma senha local antes de iniciar o banco. Esse arquivo é ignorado pelo Git.

```text
POSTGRES_DB=pokedex_dev
POSTGRES_USER=pokedex_dev
POSTGRES_PASSWORD=SUA_SENHA_LOCAL
```

### Subir os serviços e aplicar as migrações

```cmd
docker compose --env-file .env.dev config --quiet
docker compose --env-file .env.dev up -d --build --wait
docker compose --env-file .env.dev ps
docker compose --env-file .env.dev exec backend python -m alembic upgrade head
```

A validação com `config --quiet` termina sem saída quando a configuração é válida. Na listagem de serviços, `frontend` e `backend` devem estar em execução, e `db` deve aparecer como `healthy`.

### Validar a aplicação

```cmd
docker compose --env-file .env.dev exec backend python -m alembic current
curl.exe -i http://127.0.0.1:5174/api/ready
```

O Alembic mostra a revisão aplicada. Na primeira migração, o resultado é `0001 (head)`. A chamada a `/api/ready` deve retornar HTTP `200` com `{"status":"ready"}`. Ela entra pelo frontend, passa pelo proxy do Vite e chega ao backend, que executa `SELECT 1` no PostgreSQL.

Abra a [aplicação local](http://127.0.0.1:5174/) e confira se **API da coleção** aparece como **Disponível**.

### Encerrar o ambiente

```cmd
docker compose --env-file .env.dev down
```

O volume `postgres_data` preserva os dados de desenvolvimento entre execuções. O banco descartável de testes usa uma configuração separada em `infra/compose.test.yaml`.

## Conexão com o PostgreSQL de teste

Execute os comandos no CMD a partir da raiz do repositório, com o Docker Desktop em execução e as dependências de `backend/requirements.txt` instaladas em `backend/.venv`.

Na primeira configuração, crie `backend/.env` a partir do exemplo e preencha `POSTGRES_PASSWORD` com uma senha local de teste. O Compose e a API leem essa mesma configuração.

```cmd
if not exist backend\.env copy backend\.env.example backend\.env
notepad backend\.env
```

Inicie o PostgreSQL e depois a API:

```cmd
docker compose --env-file backend/.env -f infra/compose.test.yaml up -d --wait db
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --reload-dir app
```

Abra [a verificação de conexão](http://127.0.0.1:8000/ready). A API executa `SELECT 1` via SQLAlchemy e Psycopg. O resultado esperado é HTTP 200 com `{"status":"ready"}`. Uma falha de conexão retorna HTTP 503. A rota [de saúde](http://127.0.0.1:8000/health) verifica se a API responde.

O banco `pokedex_test` usa a porta local `127.0.0.1:55432` e armazena os dados em memória. Os dados de teste são descartados ao parar o contêiner. Para encerrar, pressione Ctrl+C no terminal da API e execute na raiz do repositório:

```cmd
docker compose --env-file backend/.env -f infra/compose.test.yaml down
```

## Migrações do banco de teste

Com o banco em execução, abra o CMD em `backend`. O Alembic usa a conexão configurada para a API. A primeira revisão cria a tabela `colecao` e insere a coleção compartilhada de ID 1.

```cmd
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m alembic current
```

Na primeira versão, `current` exibe `0001 (head)`. O Alembic registra a revisão aplicada em `alembic_version`, por isso repetir o upgrade preserva a coleção.
