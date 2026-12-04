# 今天吃啥（meal-decide）

一个帮助用户快速决定“今天自己做饭还是点外卖”的轻量 Web 应用。

适合不想每天在菜谱、食材和外卖店铺之间反复选择的人，也适合希望统一维护个人常点外卖库和家常菜谱的家庭用户。

官网：[https://meal.shawn99.top/](https://meal.shawn99.top/)

## 主要技术栈

- Python 3.13+
- FastAPI、Pydantic
- 原生 HTML5、Tailwind CSS CDN、原生 JavaScript
- 本地运行：Uvicorn、SQLite、aiosqlite
- 云端运行：Cloudflare Python Workers、Cloudflare D1、Workers Static Assets

## 核心功能

- 按月份查看当季食材，支持名称、品类和月份筛选。
- 按最多耗时、当季食材和排除菜谱生成三道菜推荐。
- 支持四种组菜模式：
  - `balanced`：1 道素菜、1 道荤菜、1 道随机菜。
  - `soup_combo`：1 道荤菜、1 道素菜、1 道汤羹。
  - `quick`：优先选择 15 分钟内完成的菜。
  - `seasonal_first`：优先使用当月当季食材。
- 候选不足时自动放宽耗时、当季限制和排除条件，并返回降级说明。
- 多选菜谱后生成合并买菜清单，同名食材自动汇总。
- 外卖盲盒支持预算、口味、踩雷过滤和冷却期。
- 标记“今天吃了”后会更新最近下单日期，避免短期内重复推荐。
- 独立的配置管理页面，支持食材、菜谱和外卖店铺的查看、搜索、筛选、新增、编辑与删除。
- 支持本地 SQLite 与 Cloudflare D1 双数据库运行模式。

## 快速开始

### 环境要求

- Python 3.13 或更高版本
- [uv](https://docs.astral.sh/uv/)

### 安装依赖

```bash
git clone https://github.com/Shawnten49/meal-decide.git
cd meal-decide
uv sync
```

### 本地启动

```bash
uv run uvicorn main:app --reload
```

默认访问地址：

```text
http://127.0.0.1:8000/
```

也可以使用项目脚本：

```bash
./start.sh 8000
```

停止后台服务：

```bash
./stop.sh
```

首次启动会自动创建本地 SQLite 数据库，并依据 `schema.sql` 和 `seed_data.json` 初始化基础数据。

### 页面与文档

- 首页：`/`
- 配置管理：`/admin`
- API 文档：`/docs`
- 健康检查：`/health`
- 连接检查：`/api/ping`

## 使用示例

### 查询当季食材

```bash
curl "http://127.0.0.1:8000/api/cooking/seasonal?month=12"
```

### 获取三道菜推荐

```bash
curl "http://127.0.0.1:8000/api/cooking/recommend?month=12&mode=balanced&max_minutes=25"
```

### 获取荤菜、素菜与汤羹组合

```bash
curl "http://127.0.0.1:8000/api/cooking/recommend?month=12&mode=soup_combo"
```

### 合并买菜清单

```bash
curl -X POST "http://127.0.0.1:8000/api/cooking/shopping-list" \
  -H "Content-Type: application/json" \
  -d '{"recipe_ids":[1,12]}'
```

### 获取外卖推荐

```bash
curl "http://127.0.0.1:8000/api/takeout/recommend?cooldown_days=5"
```

### 配置管理接口

```text
GET    /api/admin/ingredients
POST   /api/admin/ingredients
PUT    /api/admin/ingredients/{item_id}
DELETE /api/admin/ingredients/{item_id}

GET    /api/admin/recipes
POST   /api/admin/recipes
PUT    /api/admin/recipes/{recipe_id}
DELETE /api/admin/recipes/{recipe_id}

GET    /api/admin/takeout
POST   /api/admin/takeout
PUT    /api/admin/takeout/{place_id}
DELETE /api/admin/takeout/{place_id}
```

完整的请求和响应模型可直接查看 `/docs`。

## 配置说明

### 环境变量

| 变量 | 默认值 | 用途 |
| --- | --- | --- |
| `MEAL_DECIDE_DB` | `meal_decide.db` | 本地 SQLite 数据库文件路径 |
| `APP_HOST` | `127.0.0.1` | `start.sh` 启动后的监听地址 |
| `PORT` | `8000` | `start.sh` 未传入端口参数时使用 |
| `RELOAD` | `1` | 设为 `0` 可关闭 Uvicorn 热重载 |

Cloudflare 环境通过 `wrangler.toml` 中的 `DB` binding 访问 D1，不读取 `MEAL_DECIDE_DB`。

### 配置文件

- `pyproject.toml`：Python 依赖及依赖分组。
- `uv.lock`：锁定依赖版本。
- `wrangler.toml`：Worker、域名、D1 和静态资源绑定。
- `schema.sql`：SQLite/D1 表结构。
- `seed_data.json`：内置食材、菜谱和外卖店铺数据。

## Cloudflare Workers 部署

项目使用 Python Workers，依赖只通过 `pyproject.toml` 和 `uv.lock` 管理。

同步依赖并部署：

```bash
uv sync
uv run pywrangler d1 execute meal-db --remote --file=schema.sql
uv run pywrangler deploy
```

本地模拟 Worker：

```bash
uv run pywrangler dev
```

静态前端位于 `public/`，通过 Workers Static Assets 提供；API 请求继续由 FastAPI Worker 处理。

D1 binding：

```text
binding: DB
database_name: meal-db
```

## 项目结构

```text
.
├── main.py
├── database.py
├── models.py
├── routers/
│   ├── cooking.py
│   ├── takeout.py
│   └── admin.py
├── public/
│   ├── index.html
│   ├── admin/index.html
│   ├── favicon.svg
│   └── static/
├── schema.sql
├── seed_data.json
├── import_seed.py
├── pyproject.toml
├── uv.lock
├── wrangler.toml
├── start.sh
└── stop.sh
```

## 贡献指南

1. Fork 本仓库并从 `main` 创建独立分支。
2. 保持现有接口路径和响应结构兼容，新增数据库访问时统一使用 `DatabaseAdapter`。
3. 所有 SQL 必须使用参数绑定。
4. 修改后至少执行：

```bash
uv run python -m compileall -q main.py database.py models.py import_seed.py routers
uv run uvicorn main:app --reload
```

5. 提交 Pull Request 时说明变更内容、验证方式和可能影响的接口。

请勿提交本地数据库、虚拟环境、运行日志、Cloudflare 本地缓存、环境变量文件或 `requirements.txt`。

## 开源协议

本项目采用 [MIT License](LICENSE)。
