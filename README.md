# local-it · 内网现场 IT 资产与业务台账工作台

零外网 CDN、面向 4,000–5,000 台终端与现场 IT 运维团队的轻量级资产管理与 Excel 替代台账系统。

## 核心特性
- **资产台账全生命周期闭环**：单排极简视图（`全部设备 | 在库可用 | 已领用 | 借用记录 | 维修记录 | 已报废`），行尾一键领用、借出、报修、归还、报废，状态机双向严格联动。
- **模块化台账引擎（核心锁定 + 自由扩展）**：
  - `资产台账` 15 个核心联动字段锁定防删，同时开放自由增删自定义扩展字段与排版，实时同步表格、新增抽屉与 Excel 导入导出；
  - 支持自由新建/删除任意业务台账（如 `GMP 合规台账`、网络设备台账、许可证台账等），自动物理建表/删表。
- **固资号优先 + SN 码兜底双键弱锚定**：所有业务台账自动批量关联主资产，支持扫码/搜索固资号或 SN 码一键带出并跳转定位主资产。
- **选项字典（对标 Snipe-IT / GLPI）**：支持在新增抽屉内就地 `+` 存为常用/删除选项，及独立「选项字典」抽屉与系统设置标签页集中管理。
- **企业级安全与集成**：PBKDF2 密码哈希、`token_version` 即时吊销、登录防爆破限流、SQL 标识符白名单、AD/LDAP 域控认证与员工同步、自定义品牌 Logo、内置可拖拽 AI 助手（支持写操作人工确认）。
- **终末地工业战术风 UI（Dark / Light 双主题）**：Vue 3 + TypeScript + Naive UI + `vxe-table` 虚拟滚动与行内双击直改 + Excel 批量粘贴。

## 技术栈
- **后端**：Python 3.12 · FastAPI · Uvicorn · PyMySQL（连接池）· Pandas / OpenPyXL · ldap3 · OpenAI SDK
- **前端**：Vue 3 · TypeScript · Vite · Pinia · Vue Router · Naive UI · vxe-table
- **数据库**：MariaDB / MySQL 8
- **部署**：Docker Compose 多阶段构建单容器（端口 `8095`）

## 快速启动
```bash
cp .env.example .env
# 修改 .env 中的数据库连接与初始管理员密码
docker compose up -d --build
```
启动后访问 `http://<server-ip>:8095`，健康检查接口：`GET /api/health`。

## 运行安全单元测试
```bash
docker exec local-it python -m unittest tests/test_security.py -v
```
