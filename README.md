# local-it · 内网现场 IT 资产与业务台账工作台

零外网 CDN、面向 4,000–5,000 台终端与现场 IT 运维团队的轻量级资产管理与 Excel 替代台账系统。

## 核心特性
- **资产台账全生命周期闭环**：单排极简视图（`全部设备 | 在库可用 | 已领用 | 借用记录 | 维修记录 | 待回收 | 已报废`），行尾一键领用、借出、报修、归还、回收、报废，数据库事务级状态机双向严格联动。
- **模块化台账引擎（5 核心骨架锁定 + 自由扩展）**：
  - `资产台账` 仅锁定 5 个核心字段（`固资号`、`SN` 双跨表锚点 + `状态`、`领用人`、`部门` 流转引擎），其余描述列与自定义扩展字段均可自由增删、按设备分类动态展示；
  - 内置 `资产台账` 与 `GMP 台账` 受保护防误删；支持自由新建/删除业务子台账，自动物理建表/删表，并支持按固资号 / SN 实时引用主资产列 (VLOOKUP)。
- **固资号优先 + SN 码兜底双键弱锚定**：支持扫码/搜索固资号或 SN 码自动带出主资产信息并跳转定位，支持全端响应式（桌面端 `vxe-table` 真实分页与排序安全粘贴 + 移动端卡片流与底部导航）。
- **企业级安全与运维**：PBKDF2 密码哈希、Cookie + Bearer 双通道认证、登出即时吊销 `token_version`、可信反代限流防爆破、SVG XSS 阻断、Excel 公式注入中和、JSON 配置原子写入、内置 `mariadb-dump` 自动备份脚本与 AI 助手（写操作 RBAC + TTL 确认）。

## 技术栈
- **后端**：Python 3.12 · FastAPI · Uvicorn · PyMySQL（连接池 + 事务）· Pandas / OpenPyXL · ldap3 · OpenAI SDK
- **前端**：Vue 3 · TypeScript · Vite · Pinia · Vue Router · Naive UI · vxe-table
- **数据库**：MariaDB / MySQL 8
- **部署**：Docker Compose 多阶段构建单容器（端口 `8095`，内置 `mariadb-client`）

## 快速启动
```bash
cp .env.example .env
# 修改 .env 中的数据库连接与初始管理员密码（请勿沿用默认弱密码）
docker compose up -d --build
```
启动后访问 `http://<server-ip>:8095`，健康检查接口：`GET /api/health`。

## 自动化测试与数据库备份
```bash
# 运行全部自动化单元测试
docker exec local-it python -m unittest discover -s tests -v

# 手动触发一次数据库备份（输出至 /data/backups/local_itam_*.sql.gz）
docker exec local-it /app/scripts/backup_db.sh
```
