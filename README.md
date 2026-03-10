# Telegram 协议号项目入门方案（Telethon）

> 目标：用一套可运行、可扩展、可控风险的方式，快速搭建 Telegram 用户号（协议号）自动化项目基础。

## 1. 适用范围与边界

- 适用：个人效率工具、客服辅助、消息同步、频道内容管理、数据采集（遵守平台规则与当地法律）。
- 不建议：垃圾消息、批量骚扰、绕过风控、违规营销。
- 原则：低频、透明、可审计、可停止。

## 2. 当前模板包含什么

- `src/main.py`：项目入口，负责启动、登录、流程编排。
- `src/config.py`：环境变量读取与校验。
- `src/client.py`：Telethon 客户端构建。
- `src/tasks/basic.py`：最小任务示例（登录后发一条测试消息到“收藏夹”）。
- `src/tasks/monitor.py`：关键词监听任务（命中后转发到收藏夹）。
- `src/utils/logger.py`：统一日志格式。
- `.env.example`：凭据模板。
- `scripts/bootstrap.sh`：初始化脚本。

## 3. 目录结构

```txt
telethon_bot/
  ├─ src/
  │  ├─ main.py
  │  ├─ config.py
  │  ├─ client.py
  │  ├─ tasks/
  │  │  └─ basic.py
  │  └─ utils/
  │     └─ logger.py
  ├─ scripts/
  │  └─ bootstrap.sh
  ├─ sessions/               # 运行时自动生成，保存会话
  ├─ .env.example
  ├─ requirements.txt
  └─ README.md
```

## 4. 快速启动

1. 安装依赖

```bash
./scripts/bootstrap.sh
```

2. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`：

- `API_ID` 和 `API_HASH`：从 `https://my.telegram.org` 获取
- `PHONE_NUMBER`：登录手机号（国际格式，如 `+9715xxxxxx`）
- `SESSION_NAME`：会话名（可选）
- `TASK_MODE`：`basic`、`monitor`、`list_groups`、`invite_users`、`chat_clone` 或 `simple_clone`
- `MONITOR_SOURCE_CHATS`：要监听的聊天（逗号分隔，支持用户名或数值ID）
- `MONITOR_KEYWORDS`：关键词（逗号分隔，大小写不敏感）
- `MONITOR_FORWARD_TO`：命中后转发目标，默认 `me`（收藏夹）
- `LIST_GROUPS_EXPORT_FILE`：`list_groups` 模式导出文件路径
- `INVITE_TARGET_GROUP`：`invite_users` 模式的目标群（用户名或群ID）
- `INVITE_USERS_FILE`：`invite_users` 模式用户名来源 JSON 文件（推荐）
- `INVITE_USERNAMES`：`invite_users` 模式待邀请用户名（逗号分隔）
- `INVITE_PHONES`：`invite_users` 多账号手机号列表（`+phone1,+phone2`，会话名默认使用手机号去掉 `+`）
- `INVITE_SESSIONS_AUTO`：自动扫描 `sessions/*.session` 作为多账号来源（`true/1` 开启）
- `INVITE_SESSIONS_EXCLUDE`：自动扫描时排除的会话名（逗号分隔）
- `INVITE_ACCOUNTS`：旧格式（`session:phone;session2:phone2`），如已使用可继续
- `CHAT_CLONE_LEARN_FROM_CHAT`：`chat_clone` 模式学习来源群（用户名或群ID）
- `CHAT_CLONE_SEND_TO_CHAT`：`chat_clone` 模式主动发送目标（用户名或群ID）
- `CHAT_CLONE_ACTIVE_INTERVAL_MINUTES`：`chat_clone` 模式主动发送间隔（分钟）
- `CHAT_CLONE_MEMORY_FILE`：`chat_clone` 模式学习数据持久化文件
- `CHAT_CLONE_CONTROL_CHAT`：`chat_clone` 模式控制命令聊天（默认 `me`）
- `CHAT_CLONE_STATE_FILE`：`chat_clone` 模式运行时配置状态文件

3. 运行项目

```bash
python3 -m src.main
```

首次运行会触发 Telegram 验证码/2FA。成功后会在 `sessions/` 生成会话文件。

### 第一个使用任务（关键词监听）

在 `.env` 中设置：

```bash
TASK_MODE=monitor
MONITOR_SOURCE_CHATS=chat_a,chat_b
MONITOR_KEYWORDS=空投,btc,urgent
MONITOR_FORWARD_TO=me
```

然后运行：

```bash
python3 -m src.main
```

程序会持续监听新消息，命中关键词后自动把摘要转发到你的收藏夹。

### 获取账号所在群用户名清单

在 `.env` 中设置：

```bash
TASK_MODE=list_groups
LIST_GROUPS_EXPORT_FILE=outputs/groups.txt
```

运行：

```bash
python3 -m src.main
```

执行后会导出群列表到 `outputs/groups.txt`，字段为：`title / username / chat_id`。

### 按用户名邀请用户进群

在 `.env` 中设置：

```bash
TASK_MODE=invite_users
INVITE_TARGET_GROUP=my_group_username
INVITE_USERS_DIR=group_users
INVITE_USERS_FILE=group_users/-1001497920320.json
# 兜底：不使用文件时可手填
# INVITE_USERNAMES=user_a,user_b,@user_c
INVITE_DAILY_LIMIT=30
INVITE_INTERVAL_SECONDS=20
INVITE_INTERVAL_MIN_SECONDS=18
INVITE_INTERVAL_MAX_SECONDS=45
INVITE_LONG_PAUSE_EVERY_N=6
INVITE_LONG_PAUSE_MIN_SECONDS=120
INVITE_LONG_PAUSE_MAX_SECONDS=480
SYNC_MAX_USERS=500
SYNC_BATCH_SIZE=50
SYNC_BATCH_INTERVAL_SECONDS=0.8
```

运行：

```bash
python3 -m src.main
```

程序会逐个邀请并输出成功/失败日志。若对方隐私限制、非互相关注、权限不足，会出现对应失败信息。
支持多账号顺序执行：配置 `INVITE_PHONES` 或开启 `INVITE_SESSIONS_AUTO` 后会按账号逐个登录执行邀请。
同一个群每天只会同步一次成员信息（跨账号共享）。
邀请去重与统计为全局维度（跨账号共享），文件为 `sessions/invited_users.json`。
支持 `INVITE_USERS_DIR` 自动读取目录下全部 `*.json`（动态新增文件会自动生效）。
`INVITE_USERS_FILE` 和 `INVITE_USERNAMES` 也可一起使用，最终会自动合并去重。JSON 需包含 `username` 字段。
每次执行会同步目标群成员到 `group_users/<群ID>.json`。
为避免一次性高频拉取，同步会受 `SYNC_MAX_USERS`、`SYNC_BATCH_SIZE`、`SYNC_BATCH_INTERVAL_SECONDS` 限制。
每日上限按 `SESSION_NAME` 统计，计数文件在 `sessions/invite_quota.json`，程序重启后仍生效。
已尝试邀请过的用户名会记录在 `sessions/invited_users.json`，后续运行会自动跳过，避免重复邀请。
邀请间隔优先使用 `INVITE_INTERVAL_MIN_SECONDS` ~ `INVITE_INTERVAL_MAX_SECONDS` 随机区间；未启用时才使用 `INVITE_INTERVAL_SECONDS` 固定值。
支持每 `INVITE_LONG_PAUSE_EVERY_N` 次邀请后执行一次随机长暂停（`INVITE_LONG_PAUSE_MIN_SECONDS` ~ `INVITE_LONG_PAUSE_MAX_SECONDS`）。
为风控安全，失败尝试同样计入每日次数。

### 协议号学习群话术并主动发言

在 `.env` 中设置：

```bash
TASK_MODE=chat_clone
CHAT_CLONE_LEARN_FROM_CHAT=-1002262772220
CHAT_CLONE_SEND_TO_CHAT=-1002861387822
CHAT_CLONE_ACTIVE_INTERVAL_MINUTES=30
CHAT_CLONE_MEMORY_FILE=sessions/chat_clone_memory.json
CHAT_CLONE_CONTROL_CHAT=me
CHAT_CLONE_STATE_FILE=sessions/chat_clone_state.json
```

运行：

```bash
python3 -m src.main
```

程序会持续监听学习群新消息，学习上下句关系，并按配置间隔向目标群主动发送学习语料中的文本。
可在 `CHAT_CLONE_CONTROL_CHAT` 里发送命令热更新配置，无需重启：

```text
克隆 状态
克隆 开启
克隆 关闭
克隆 学习群 -1001234567890
克隆 发送群 -1001234567890
克隆 间隔 30
```

### 极简模式（推荐先用）

在 `.env` 中设置：

```bash
TASK_MODE=simple_clone
SIMPLE_LEARN_CHAT=-1002262772220
SIMPLE_SEND_CHAT=-1002861387822
SIMPLE_INTERVAL_MINUTES=30
```

这套模式只做三件事：学习、存储、定时发送，代码在 `src/tasks/simple_clone.py`，便于快速看懂和改动。

## 5. 推荐工程化路线（从 0 到 1）

1. M0（今天）：跑通登录 + 发送测试消息（当前已具备）
2. M1：把业务逻辑拆成多个任务模块（拉群消息、自动回复、关键词监控）
3. M2：加持久化（SQLite/PostgreSQL）记录任务状态与去重
4. M3：加调度器（APScheduler/Celery）做定时和重试
5. M4：容器化与部署（Docker + PM2/Systemd + 监控告警）

## 6. 风控与稳定性基线（必须做）

- 限速：消息发送设置最小间隔，避免连续高频请求。
- 重试：遇到 `FloodWaitError` 时按返回秒数等待。
- 幂等：每次任务有唯一 ID，防止重复发送。
- 可观察性：日志至少记录 `账号/任务ID/目标/结果/异常`。
- 紧急开关：保留全局暂停开关（环境变量或控制表）。

## 7. 多账号场景建议

- 一个账号一个 session 文件，不混用。
- 通过 `SESSION_NAME` 区分实例，建议统一命名：`country-purpose-index`。
- 为每个账号设置独立任务队列和速率限制。
- 不要在短时间内切换大量 IP/设备指纹。

## 8. 常见问题

- 登录失败：确认手机号格式、验证码是否过期、2FA 密码是否正确。
- 被限流：降低频率，等待 `FloodWaitError` 返回的秒数后重试。
- 会话失效：删除对应 session 重新登录，并排查登录环境变化是否过大。

## 9. 下一步可直接扩展的模块

- `src/tasks/reply.py`：私聊自动回复
- `src/tasks/monitor.py`：关键词监听并写入数据库
- `src/tasks/broadcast.py`：受控广播（白名单 + 频控 + 去重）
- `src/storage/`：SQLite/PostgreSQL 存储层
- `src/scheduler/`：定时任务与失败重试

## 10. 合规提醒

Telegram 用户号自动化属于高风控场景。项目上线前请明确：

- 目标行为符合 Telegram ToS
- 目标用户已授权接收消息
- 数据采集与存储符合当地法律
