# OH-002 本地开发指南

OH-003 支持本地书写者和多语言笔迹档案管理。需要 SQLite 3.35 或以上版本。项目不需要 GPU、模型或外部数据库。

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

Windows PowerShell 使用 `py -3.12 -m venv .venv` 和 `.venv\Scripts\Activate.ps1`。打开 <http://127.0.0.1:8000/>，确认页面显示书写者列表或创建提示，以及 SQLite 和数据规范版本。Ctrl+C 停止。已有依赖和构建产物时，重新激活环境并执行最后一条即可离线启动。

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
| .local/studio.sqlite3 | 首次启动自动建立，含版本元数据、书写者和笔迹档案 |
| tests | 临时目录隔离的后端测试及 OH-001 校验测试 |

启动前可用 `export OH_DATA_DIR="$HOME/oh-data"` 指定本地目录，Windows 用 `$env:OH_DATA_DIR="$HOME/oh-data"`。切换目录不会迁移旧库。数据库版本与笔迹规范版本独立。服务仅用于本机开发，无登录保护，保持回环地址绑定。不要提交真实笔迹、数据库或凭据。

## 验收与排错

```sh
python -m unittest discover -s tests -v
python tools/validate.py examples/samples.jsonl
npm --prefix frontend run build
```

访问 <http://127.0.0.1:8000/api/health>。正常返回 HTTP 200 及 status、database、schema_version。启动时目录不可写会导致启动失败。运行中数据库不可读或版本不兼容时返回 503，先备份并检查目录与版本，不要直接删除数据库。开发模式下停止后端，点击“重新检查”应显示连接失败，重启后再次检查应恢复。

## OH-003 书写者与档案管理

1. 在左栏新建书写者，输入昵称和可选备注。同名书写者通过 ID 区分，可用昵称或 ID 搜索。
2. 选中书写者，新建档案。例如分别创建「中文 / 日常笔记」「中文 / 工整楷书」「英文 / 日常笔记」。卡片上的字符是语言标识，当前尚未录入真实手稿。
3. 使用语言筛选框查看档案。编辑可修改风格、语言和备注。更名不改变内部 ID。与 OH-001 一致，中文默认使用 zh-CN，另保留 zh 表示未指定地区。
4. 删除需确认，无法撤销。书写者仍有档案时必须先逐份处理。档案目前只保存元数据，后续样本和模型接入时需要扩展依赖检查。

首次启动将 OH-002 数据库从版本 1 事务升级到 2，保留原有元数据。升级前可停服备份 studio.sqlite3。如需回到 OH-002，请使用旧备份或独立数据目录。数据规范版本仍为 0.1.0。

### 本地 API

| 集合路径 | POST 和 PUT 的 JSON 字段 |
| --- | --- |
| /api/writers | name、notes |
| /api/writers/{writer_id}/profiles | language、style、notes |

集合支持 GET 列表和 POST 新建。路径追加对应资源 ID 后支持 GET、PUT 全量更新和 DELETE。notes 可省略，默认空字符串，最多 500 字符。昵称和风格去除首尾空白后为 1～80 字符。语言取值见 [OH-001](data-specification.md)。同一书写者同一语言的风格名按大小写精确匹配，不允许重复。

创建返回 201，删除返回 204。资源缺失或档案与书写者不匹配返回 404，重名冲突或关联删除受阻返回 409，输入不合规返回 422。书写者是本地数据分组，不提供用户登录或访问权限隔离。
