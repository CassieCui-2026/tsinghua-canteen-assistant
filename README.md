# 饭有谱 · 清华园饮食助手

面向在清华园就餐的同学。饭前按食堂、预算和忌口挑一餐，饭后用照片或文字记下实际吃的内容，再看下一餐的搭配如何变化。支持食堂、外卖和家常菜。课程项目，当前应用版本为 v0.4.1。

**[下载 Windows 64 位便携版](https://github.com/CassieCui-2026/tsinghua-canteen-assistant/releases/download/v0.4.1/Canteen-Windows-x64-v0.4.1.zip)** · [发布记录](https://github.com/CassieCui-2026/tsinghua-canteen-assistant/releases) · [产品说明与课程演示](docs/产品说明.md)

## 一句话点餐、营养反馈与两周回顾

点餐支持川菜、湘菜和粤菜。输入“想吃川菜，预算30元”，会列出主菜的菜单分类或菜名依据。点「换一份」会保留当前预算、食堂、菜系和忌口，并优先尝试较少出现的主菜。点「按档案重新搭配」即可回到档案偏好。找不到符合条件的搭配时会提示。

在「今天」输入“紫荆园午餐 15 元以内，想吃清淡点”。离线解析常用的餐次、食堂、金额、清淡偏好和不吃的食材。本次金额与个人预算取更低值，配不齐三类时可显示标有缺项的预算内备选。

在「我的」勾选每周训练日。训练和增肌目标提高蛋白质估算较高搭配的排序；当天主食、蔬菜、蛋白质种类及加餐影响下一餐的选择。未拆分的混合菜不推算成确切的蔬菜或主食份量。

在「记餐」可输入“无糖豆浆250ml”，或按实际吃下的量抄录包装标签。外卖、饮料可主动点击百炼估算，把名称、份量、油糖或做法描述发送给模型。对菜品估算一份后再选“一半”，四项营养都按 0.5 折算。「记录」区分参考配方、类别粗估、标签、模型估算和未知项，显示热量、蛋白质、脂肪和碳水的已知合计。

在「记录」选定日期，可比较向前两个连续七天。回顾显示实际记录天数、蔬菜出现天数、不同食物名称数、已识别蛋白质来源，并对比有记录日的蔬菜出现率。缺记日不按零摄入处理。

## 第一次使用

1. 完整解压 Windows ZIP，进入 Canteen 文件夹，双击「双击启动.cmd」。电脑无需另装 Python 或 Node.js。
2. 浏览器会打开本机页面。首次体验可点「使用演示账号」查看样例；注册自己的账号后，饮食日历从空白开始。
3. 在「我的」设置每餐的食堂、预算和忌口。到「今天」选择一餐，查看搭配、换菜或开始记餐。
4. 服务运行时保留启动窗口。使用结束后按 Ctrl+C。再次打开同一目录的启动程序，即可查看已保存的记录。

菜单、规则推荐、手动记餐和历史记录可离线使用。GitHub 提供代码和下载，应用和 SQLite 数据库在使用者自己的电脑运行。

## 启用照片识别

在应用目录将 `.env.example` 复制成 `.env`。把自己的北京地域百炼密钥填入 `DASHSCOPE_API_KEY`，保留默认模型 `qwen3-vl-plus`；已有业务空间专属地址时，将其 OpenAI 兼容 Base URL 填入 `VISION_BASE_URL`。保存后重启应用。[阿里云密钥获取指南](https://help.aliyun.com/zh/model-studio/get-api-key)

「就吃这个」和「不吃食堂」都支持图片。选择 JPG 或 PNG（最多 6 MB）后，点击「发送照片至百炼并识别」才会把图片发送给模型，费用和额度归属于自己的云账号。先核对候选，再保存。没有密钥时可以手动记录。文字推荐理由使用独立配置 `DEEPSEEK_API_KEY`，未配置或调用失败时使用本地模板。

## 从源码运行

以下为 Windows PowerShell 命令，在仓库根目录执行。开发环境需预装 uv 和带 npm 的 Node.js 22。便携版用户可跳过本节。

```powershell
uv venv --python 3.11
uv pip install --python .venv/Scripts/python.exe -r backend/requirements.txt
if (!(Test-Path data/app.db)) { Copy-Item data/menu-seed.db data/app.db }
npm --prefix frontend ci
npm --prefix frontend run build
.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

浏览器打开 `http://127.0.0.1:8000`。开发前端时可另开终端执行 `npm --prefix frontend run dev`，Vite 会把 API 请求转给 8000 端口。源码附带的 `data/menu-seed.db` 只含食堂、营业时段和已整理分类的菜品，首次启动时复制即可。已有个人记录时请保留原来的 app.db。

| 目录 | 内容 |
| --- | --- |
| backend/app | FastAPI 接口、推荐筛选、营养估算、图片识别、模型调用 |
| frontend/src、frontend/public | React + TypeScript 页面、样式和水彩插画 |
| data | 原始菜谱 CSV 与干净的菜单种子库，涵盖 15 家食堂、1,004 条菜品记录 |
| docs | 产品说明、演示步骤、版本差异和功能边界 |

## 数据与升级

本地账号、偏好和餐食记录在 `data/app.db`，照片在 `data/uploads/`，密钥在 `.env`。备份时先关闭程序。升级时把新版本解压到新文件夹，保留旧文件夹作为备份，再将旧版的这三项复制到新版对应位置。分享给组员时请发送发布页链接。新版本启动时会为已有记录库补充训练日和加餐字段。
