# Testry

Testry 是独立的测试平台，用来测试知答（SmartKB）和其他提供 HTTP API 的系统。它不读取知答的数据库，也不引用知答的代码。

六个阶段都已接上：注册和项目、OpenAPI 导入、按文档生成并审核用例、审核后的 Pytest 执行、失败分析、缺陷和测试报告。用例和脚本默认待审核。执行地址只能是项目里配置过的环境。一次失败会写成事实、推测和待确认事项，不会自动判定为代码缺陷。

## 本地开发

需要 Docker、Python 3.12 和 Node.js。

```powershell
cd D:\development\TestPilot
copy .env.example .env
docker compose up -d postgres
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

另一个终端：

```powershell
cd D:\development\TestPilot\frontend
npm install
npm run dev
```

打开 http://127.0.0.1:5174 。知答的本地地址是 `http://127.0.0.1:8000`。数据库用本机 `5433`，避免和知答的 `5432` 冲突。

空库可以准备演示账号，这一步只创建账号、项目和环境，不写入虚构的执行结果：

```powershell
cd D:\development\TestPilot\backend
.\.venv\Scripts\python.exe seed_demo.py
```

账号是 `demo@example.com`，密码是 `demo-pass1`。然后在页面上导入 `http://127.0.0.1:8000/openapi.json`，审核用例和脚本后再执行。当前这台机器上的演示数据在账号 `pilot@example.com` 下，已经有一次真实的知答执行、一条待确认缺陷和一份报告。

## 检查

后端测试使用 SQLite，不连接 PostgreSQL：

```powershell
cd D:\development\TestPilot\backend
.\.venv\Scripts\python.exe -m pytest tests
```

前端构建检查：

```powershell
cd D:\development\TestPilot\frontend
npm run build
```

## Docker Compose

开发和完整部署不要同时占用 `8010` 和 `5174`。完整部署：

```powershell
cd D:\development\TestPilot
copy .env.example .env
docker compose up -d --build
```

页面在 http://127.0.0.1:5174 ，接口在容器内由网页的 `/api` 转发。Postgres 仍映射到本机 `5433`。

## 简历描述

独立设计并实现 AI 辅助接口测试平台 Testry。平台与被测系统知答分离，通过 OpenAPI 导入接口，按文档字段和状态码生成用例，人工审核后生成 Pytest 并只向已配置环境发请求。执行结果保存请求、响应和失败日志；失败分析区分事实、推测和待确认事项，缺陷需人工提交，报告按真实执行结果统计通过率并支持 HTML 导出。技术栈为 React、TypeScript、FastAPI、PostgreSQL 和 Docker Compose。
