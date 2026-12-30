# OH-002 本地开发指南

当前里程碑可启动 Studio，检查 API、SQLite 和 OH-001 规范版本。书写者管理从 OH-003 开始。项目不需要 GPU、模型或外部数据库。

## 首次运行

准备 Python 3.12、Node.js 22.12+ 和 npm。以下命令在项目根目录执行，首次下载依赖需要联网。

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Windows PowerShell 使用 `py -3.12 -m venv .venv` 和 `.venv\Scripts\Activate.ps1`。打开 <http://127.0.0.1:8000/>，确认页面显示服务已就绪、SQLite 及规范版本。Ctrl+C 停止。已有依赖和构建产物时，重新激活环境并执行最后一条即可离线启动。

## 开发模式

- 终端一激活虚拟环境后执行 `python -m uvicorn backend.main:app --reload --reload-dir backend --reload-dir schemas`。变更 JSON Schema 后手动重启后端。
- 终端二执行 `npm --prefix frontend run dev`，使用 <http://127.0.0.1:5173/>。Vite 把 /api 请求转发到本机 8000 端口。
- 8000 根路径只提供已构建的页面。若返回 404，先构建前端再重启后端。5173 端口被占用时，先关闭旧进程。

## 目录与运行数据

| 位置 | 用途 |
| --- | --- |
| backend/main.py | FastAPI 工厂、SQLite 初始化、健康检查、静态文件 |
| frontend/src | Vue 3 与 TypeScript 页面 |
| schemas/sample.schema.json | 规范版本的唯一来源 |
| .local/studio.sqlite3 | 首次启动自动建立，只含数据库版本元数据 |
| tests | 临时目录隔离的后端测试及 OH-001 校验测试 |

启动前可用 `export OH_DATA_DIR="$HOME/oh-data"` 指定本地目录，Windows 用 `$env:OH_DATA_DIR="$HOME/oh-data"`。切换目录不会迁移旧库。数据库版本与笔迹规范版本独立。服务仅用于本机开发，无登录保护，保持回环地址绑定。不要提交真实笔迹、数据库或凭据。

## 验收与排错

```sh
python -m unittest discover -s tests -v
python tools/validate.py examples/samples.jsonl
npm --prefix frontend run build
```

访问 <http://127.0.0.1:8000/api/health>。正常返回 HTTP 200 及 status、database、schema_version。启动时目录不可写会导致启动失败。运行中数据库不可读或版本不兼容时返回 503，先备份并检查目录与版本，不要直接删除数据库。开发模式下停止后端，点击“重新检查”应显示连接失败，重启后再次检查应恢复。
