# Pokédex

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
