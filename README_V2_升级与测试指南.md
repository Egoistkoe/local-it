# local-it v2.1 架构与测试运维指南

## 架构概览
- **后端模块化路由（`app/routers/`）**：
  - `app/routers/auth.py`（登录限流、可信反代 XFF、会话 `token_version` 登出即失效、账号与角色）
  - `app/routers/assets.py`（资产台账、事务化领用/归还、员工档案、字段级审计日志、仪表盘统计）
  - `app/routers/gmp.py`（GMP 合规台账 CRUD、动态列模板、导入/导出）
  - `app/routers/ledgers.py`（模块化台账、动态字段、列布局与选项字典、内置模块防穿透保护）
  - `app/routers/ops.py`（事务化维修工单、借用记录、待回收与报废联动）
  - `app/routers/reports.py`（Excel 导入模板、全量/周报/月报/年报导出与历史下载、公式注入中和）
  - `app/routers/settings.py`（品牌 Logo、AD/LDAP 域控同步、AI 助手与 RBAC 二次确认）
- **统一前端 SPA（`frontend/`）**：
  - 构建产物输出至 `static/v2/`，由 FastAPI 根路径 `/` 直接提供服务（零外网 CDN）；
  - 桌面端为 `vxe-table` 真实服务端分页表格 + 双击直改 + 按视觉行序安全粘贴；移动端（`<= 768px`）自动切换为工业卡片流与底部导航栏。

## 构建、测试与备份
```bash
# 一键多阶段构建并启动（端口 8095）
docker compose up -d --build

# 运行单元测试（安全、状态机、RBAC、动态台账保护、AI 确认协议、导入与公式中和）
docker exec local-it python -m unittest discover -s tests -v

# 手动测试数据库定时备份脚本
docker exec local-it /app/scripts/backup_db.sh
```
