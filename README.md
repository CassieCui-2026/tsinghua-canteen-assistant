# 饭有谱 · 清华园饮食助手

在清华园，饭前按预算和口味找一餐，饭后按实际吃下的份量记一餐。饭有谱把食堂、外卖和家常菜放进同一本饮食日历，并用当天已记录的饮食帮助安排下一餐。

**应用版本 v0.4.2** · [Windows 64 位便携包](https://github.com/CassieCui-2026/tsinghua-canteen-assistant/releases/download/v0.4.2-r1/Canteen-Windows-x64-v0.4.2-r1.zip) · [发布页和源码包](https://github.com/CassieCui-2026/tsinghua-canteen-assistant/releases/tag/v0.4.2-r1) · [产品说明与课程演示](docs/产品说明.md)

## 三分钟上手

1. 下载 Windows 便携包，**完整解压**到可写目录，进入 `Canteen` 文件夹，双击 `双击启动.cmd`。浏览器会自动打开本机页面，电脑无需另装 Python 或 Node.js。
2. 用演示账号体验历史记录，或注册账号从空白日历开始。在「我的」填写常去食堂、每餐预算、忌口和过敏原。需要时勾选训练日。
3. 在「今天」选餐，或输入「想吃川菜，预算30元」。点「换一份」可沿用条件并优先换一道主菜。也可以接着说「再换一下，预算二十」。
4. 在「就吃这个」或「不吃食堂」记录实际吃的菜。支持拍照、文字、分份和包装标签。保存后在「记录」查看当天营养和两周回顾。

## 模型配置

离线即可查菜单、按本地规则点餐、手动记餐和看记录。使用百炼时，在解压目录复制 `.env.example` 为 `.env`，填入北京地域的 `DASHSCOPE_API_KEY`，然后重启。使用自己的业务空间时，把 OpenAI 兼容 Base URL 填到 `VISION_BASE_URL`。`VISION_MODEL` 默认是 `qwen3-vl-plus`。[百炼密钥获取说明](https://help.aliyun.com/zh/model-studio/get-api-key)

| 操作 | 发送给模型的内容 |
| --- | --- |
| 勾选百炼理解并提交一句话点餐 | 该句点餐文字 |
| 点击「发送照片至百炼并识别」 | 选中的 JPG 或 PNG 照片，最多 6 MB |
| 点击百炼营养估算 | 该项食物的名称或份量描述 |

模型识别后请核对菜名和份量再保存。未配置密钥或服务暂时不可用时，可使用本地规则和手工记餐。「为什么推荐这餐？」可选用独立配置 `DEEPSEEK_API_KEY`，缺少配置或调用失败时显示本地理由。

## 从源码运行

在仓库根目录执行以下 PowerShell 命令。开发环境建议用 Python 3.11、uv 和带 npm 的 Node.js 22。

```powershell
uv venv --python 3.11
uv pip install --python .venv/Scripts/python.exe -r backend/requirements.txt
if (!(Test-Path data/app.db)) { Copy-Item data/menu-seed.db data/app.db }
npm --prefix frontend ci
npm --prefix frontend run build
.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

打开浏览器访问 `http://127.0.0.1:8000`。需要前端热更新时保留后端，再另开终端运行 `npm --prefix frontend run dev`。

测试从仓库根目录运行。在开发环境中，测试会用种子库副本检查点餐、换餐、记录、营养折算和周期统计。

```powershell
$env:PYTHONPATH = 'backend'
.venv/Scripts/python.exe -m unittest discover -s tests -v
```

| 路径 | 内容 |
| --- | --- |
| `backend/app` | FastAPI、点餐解析、菜单筛选、营养估算、SQLite 操作和模型调用 |
| `frontend/src`、`frontend/public` | React 和 TypeScript 界面、水彩插画 |
| `data/menu-seed.db` | 源码包的干净菜单种子库，包含 15 家食堂和 1,004 条菜品记录 |
| `tests`、`docs` | 回归测试、产品说明、v2 对比和课堂演示步骤 |

## 数据与升级

退出时关闭启动窗口，或在窗口内按 Ctrl+C。SQLite 记录在 `data/app.db`，餐盘照片在 `data/uploads/`，模型配置在 `.env`。如需升级并保留记录，先退出旧版，再将新版解压到新目录，并把旧目录中这些项目复制到对应位置。建议保留旧目录作为备份。发布包中的数据库仅含菜谱基础数据和可供初始化的演示素材，个人记录、照片和密钥留在本机。

`v0.4.2-r1` 是源码、文档和安装包的整理版，运行的应用版本为 v0.4.2。
