# 涉火涉爆案件知识库智能分析系统

一个面向涉火涉爆案件材料的知识库系统，后端使用 FastAPI，前端使用 Vue 3 + Vite，检索侧结合本地向量库与 Neo4j 知识图谱。

## 目录结构

```text
fire-explosion-kb/
├── backend/                 # FastAPI 后端
│   ├── app/
│   │   ├── api/             # 路由、依赖注入、接口鉴权
│   │   ├── core/            # SQLite、Chroma、Neo4j、LLM 等底层适配
│   │   ├── evaluation/      # RAG 评测逻辑
│   │   ├── models/          # Pydantic 数据模型
│   │   ├── services/        # 文档处理、检索、问答、图谱等业务服务
│   │   └── utils/           # 文件和文本工具
│   ├── evals/               # 评测入口
│   ├── tests/               # 后端测试
│   ├── data/                # 本地运行数据，已忽略
│   ├── .env                 # 本地配置，已忽略
│   └── requirements.txt
├── frontend-vue/            # Vue 前端
│   ├── public/
│   ├── src/
│   │   ├── api/
│   │   ├── layouts/
│   │   ├── router/
│   │   ├── stores/
│   │   ├── styles/
│   │   ├── types/
│   │   └── views/
│   ├── package.json
│   └── vite.config.ts
├── docs/                    # 项目说明、实验文档、截图归档
│   └── screenshots/
├── docker-compose.yml       # Neo4j / Chroma 基础服务
├── Dockerfile               # 后端容器镜像
├── Makefile                 # 常用命令
└── README.md
```

## 本地启动

后端配置在 `backend/.env`。至少确认 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`、`NEO4J_URI`、`NEO4J_USER`、`NEO4J_PASSWORD` 可用。

启动基础服务：

```powershell
docker compose up -d neo4j chroma
```

如果本机没有 Docker，也可以使用本地 Neo4j，只要 `bolt://localhost:7687` 可访问即可。当前配置里 Chroma 使用 `backend/data/chroma` 本地持久化目录时，不需要单独启动 Chroma HTTP 服务。

启动后端：

```powershell
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

启动前端：

```powershell
cd frontend-vue
npm install
npm run dev
```

访问地址：

- 前端：http://localhost:5173
- 后端健康检查：http://localhost:8000/api/v1/health
- Neo4j Browser：http://localhost:7474

## 常用命令

```powershell
# 安装全部依赖
make install

# 启动基础服务
make run-infra

# 启动后端
make run-backend

# 启动前端
make run-frontend

# 运行后端测试
make test
```

## 目录清理规则

以下内容是本地运行或调试产物，不应进入项目源码：

- Python 缓存：`__pycache__/`、`.pytest_cache/`
- 前端依赖和构建产物：`frontend-vue/node_modules/`、`frontend-vue/dist/`
- 运行日志：`*.log`、`.codex-runlogs/`
- 本地数据和上传文件：`data/`、`backend/data/`、`backend/storage/`
- 本地配置：`.env`、`backend/.env`
- 前端根目录截图：`frontend-vue/*.png` 等
