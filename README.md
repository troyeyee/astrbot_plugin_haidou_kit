<p align="center">
  <img src="logo.png" width="120" alt="海斗工具箱">
</p>

<h1 align="center">海斗工具箱</h1>

<p align="center">
  AstrBot 插件：英雄联盟「海克斯大乱斗」隐藏分查询、近期战绩图片、英雄与海克斯适配、出装加点与排行榜。
</p>

> 数据来自公开站点 [ARAMKit](https://aramkit.cn)，非 Riot / 腾讯官方数据，仅供娱乐参考。

## 功能

- 玩家隐藏分 / 表现分查询，生成与 ARAMKit 风格一致的战绩长图
- 最近对局明细：胜负、蓝红方、KDA、参团率、经济/输出/承伤占比、伤害转化
- 对局隐藏分：均值、己方、敌方
- 装备、海克斯、召唤师技能图标
- 队友列表与各自隐藏分
- 按群聊+成员绑定账号；绑定后无参数指令直接查，也支持群里发「隐藏分 名称#Tag」
- 英雄报告：强度、推荐海克斯、海克斯组合、技能加点、核心装备、出装路线
- 海克斯报告：全局强度、适配英雄、组合、搭配装备
- 英雄 / 海克斯 / 装备排行榜，支持梯队筛选与分页
- 可选 LLM 工具：自然语言调用查询
- 图片渲染失败自动降级为文字结果
- 玩家数据 60 秒缓存、用户查询冷却；base64 模式下图标磁盘缓存

## 效果预览

![玩家战绩卡片](docs/preview.jpg)

![英雄报告](docs/champion.jpg)

## 指令 / Commands

所有指令都支持带或不带前导 `/`。中文前缀支持 `海斗` / `海克斯`，英文前缀支持 `hex` / `hd`。

| 功能 | 中文 | English |
| --- | --- | --- |
| 玩家查询 | `/海斗 名称#Tag [5\|10\|20]`<br>`/海克斯 名称#Tag`<br>`海斗 名称#Tag`（免 `/`） | `/hex name#tag [5\|10\|20]`<br>`hex name#tag` |
| 绑定账号 | `/海斗绑定 名称#Tag`<br>`/海克斯绑定 名称#Tag` | `/hex bind name#tag`<br>`/hexbind name#tag` |
| 解绑账号 | `/海斗解绑`<br>`/海克斯解绑` | `/hex unbind`<br>`/hexunbind` |
| 英雄报告 | `/海斗英雄 阿狸`<br>`/海克斯英雄 阿狸` | `/hex hero 阿狸`<br>`/hexhero 阿狸` |
| 海克斯报告 | `/海斗海克斯 泰坦的坚决`<br>`/海克斯详情 泰坦的坚决` | `/hex augment 泰坦的坚决`<br>`/hexaugment 泰坦的坚决` |
| 排行榜 | `/海斗排行 英雄\|海克斯\|装备 [S/A/B] [页码]` | `/hex rank champion\|augment\|item [S/A/B] [page]` |
| 数据版本 | `/海斗版本` `/海克斯版本` | `/hex version` `/hexversion` |
| 帮助 | `/hexhelp` `/海克斯帮助` `/海斗帮助` | `/hex help` |

示例：

```text
/海斗 DemoPlayer#00001 5
海斗 DemoPlayer#00001
海克斯 DemoPlayer#00001
/海克斯绑定 DemoPlayer#00001
/hex bind DemoPlayer#00001
/海斗英雄 阿狸
/hex augment 泰坦的坚决
/hexhelp
```

说明：

- `/海克斯 名称#Tag` 会识别为玩家查询；`/海克斯 泰坦的坚决` 会识别为海克斯详情。
- 绑定按「平台 + 群聊 + 成员」隔离，只对当前群/私聊生效。
- 绑定后，无参数的 `/海斗`、`/海克斯` 会用绑定账号查询；`/海斗英雄`、`/海斗海克斯` 会用绑定账号最近一局的数据。
- 群聊关键词触发：`隐藏分 名称#Tag`；只发 `隐藏分` 时会使用当前群绑定账号（可在配置中关闭）。

### 场次与统计口径

- 图片展示场次支持 **5 / 10 / 20**，默认 **5 场**；例如 `/海斗 名称#Tag 10`。
- 「表现统计」固定按最近 **20 场** 计算，和参考图一致。
- 统计口径：
  - 场均 KDA = `Σ(K+A) / ΣD`
  - 参团率 / 伤害比 / 承伤比 / 经济比 / 补刀比 = 每场比例的平均值
  - 伤害转化 = `Σ伤害 / Σ金币`
  - 场均时长 = `Σ时长 / 场次`
  - 胜负：`matchResult % 2 == 0` 为胜；`teamId 100` 蓝方、`200` 红方
- 表现分等级可在配置中修改，默认：

| 等级 | 表现分 | 默认称号 |
| --- | --- | --- |
| S | 90–100 | 赤兔马 |
| A | 80–89 | 汗血宝马 |
| B | 60–79 | 上等马 |
| C | 50–59 | 中等马 |
| D | 0–49 | 下等马 |

## 安装

### 方式一：本地插件目录

把本目录放到 AstrBot 的 `data/plugins/` 下：

```text
AstrBot/
└── data/
    └── plugins/
        └── astrbot_plugin_haidou_kit/
            ├── main.py
            ├── metadata.yaml
            └── ...
```

重启 AstrBot，或在 WebUI「插件」页面重载插件。

> 如果同时安装了 `astrbot_plugin_haidou`、`astrbot_plugin_hextechmayhem` 等同样注册 `/海斗` 的插件，建议停用其中一个，避免同一句话触发两次回复。

### 方式二：从 GitHub 安装

把仓库推到 GitHub 后，在 AstrBot WebUI「插件 → 插件市场 → 从 URL 安装」填入仓库地址，或在 `data/plugins/` 下手动 `git clone`。

### 发布到 AstrBot 插件市场

1. 确认 `metadata.yaml` 中 `repo` 已填写为真实仓库地址。
2. 推送到 GitHub。
3. 前往 <https://cloud.astrbot.app/publish> 注册并提交插件。
4. 插件压缩包需小于 16MB；本插件当前资源约 1MB，满足要求。

## 配置

配置项在 WebUI「插件 → 海斗工具箱 → 配置」中修改，定义见 [`_conf_schema.json`](_conf_schema.json)。

主要配置：

| 配置 | 默认 | 说明 |
| --- | --- | --- |
| `Basic.bot_name` | `海斗工具箱` | 图片底部展示名 |
| `Query.default_matches` | `5` | 图片默认展示场次 |
| `Query.max_matches` | `20` | 图片最大展示场次 |
| `Query.stats_matches` | `20` | 表现统计样本场次 |
| `Query.cooldown_seconds` | `10` | 同一用户查询冷却 |
| `Query.cache_ttl_seconds` | `60` | 玩家数据缓存 |
| `Query.stale_cache_ttl_seconds` | `600` | 过期数据可先返回并后台刷新的时长 |
| `Query.passive_trigger` | `true` | 群聊关键词触发 |
| `Query.bind_enabled` | `true` | 允许绑定账号 |
| `Render.device_scale_factor_level` | `normal` | 图片清晰度：`normal` / `high` / `ultra` |
| `Render.icon_mode` | `base64` | 图标加载方式；`base64` 由插件缓存并内联图标 |
| `Render.render_quality` | `80` | 输出 JPEG 质量 |
| `Render.render_cache_ttl_seconds` | `604800` | 渲染图片缓存保留时间（按内容 hash 复用） |
| `Features.enable_llm_tool` | `true` | 是否允许 LLM 调用 |
| `DataSource.proxy` | 空 | 可选 HTTP 代理 |
| `Tier.thresholds` / `Tier.labels` | 见上表 | 表现分等级与称号 |

## 数据源

本插件只访问 ARAMKit 的公开页面与数据文件：

| 用途 | 地址 |
| --- | --- |
| 玩家评分 | `https://api.aramkit.cn/rating?gameName=...&tagLine=...` |
| 数据版本 | `https://aramkit.cn/zh-CN/champions` 页面内的版本号 |
| 英雄/海克斯/装备排行 | `https://data.aramkit.cn/data/{dataVersion}/stats/all/*.json` |
| 英雄/海克斯详情 | 同上 `champion-details/*.json`、`augment-details/*.json` |
| 静态资源与图标 | `https://data.aramkit.cn/resources/{resourceVersion}/zh-CN/resources/*.json` |

实现上做了：

- 60 秒玩家缓存，过期后可在 `stale_cache_ttl_seconds` 内先返回旧数据并后台刷新；查询末尾加 `刷新` 可强制刷新
- 静态数据 6–24 小时磁盘缓存
- 渲染结果按报表内容 hash 持久化缓存，玩家卡/详情卡/排行卡数据未变化时直接复用图片
- base64 模式下的图标磁盘缓存（提高图标下载并发）与过期清理
- 查询玩家数据与资源加载并行，版本发现单飞，启动时后台预热资源
- ARAMKit 资源缺失的新海克斯，按需从 CommunityDragon 的 `cherry-augments.json` 补全名称/图标
- 请求并发上限、超时与重试
- 数据源异常时返回友好提示，不抛出 traceback

> ARAMKit 是第三方站点，接口没有公开稳定性承诺。公开大规模使用前，建议先联系 `admin@aramkit.com` 获得许可，并保持低请求频率。

## 项目结构

```text
astrbot_plugin_haidou_kit/
├── main.py              # 插件入口、指令、被动触发、LLM 工具
├── aramkit.py           # HTTP 客户端、版本发现、缓存、错误映射
├── report.py            # 对局解码、统计聚合、等级映射、视图模型
├── render.py            # 模板渲染、图标解析、空图检测、文本兜底
├── template.html        # 玩家战绩卡片
├── detail.html          # 英雄/海克斯/排行通用卡片
├── _conf_schema.json    # WebUI 配置
├── metadata.yaml        # 插件市场元数据
├── requirements.txt
├── logo.png
├── docs/
└── tests/
```

## 开发与测试

```bash
# 在 AstrBot 仓库根目录执行
uv run pytest -q data/plugins/astrbot_plugin_haidou_kit/tests
uv run ruff check data/plugins/astrbot_plugin_haidou_kit
uv run ruff format data/plugins/astrbot_plugin_haidou_kit
```

测试覆盖：

- `名称#Tag` 解析（全角 `＃`、空格、大小写）
- `matchResult` 胜负与蓝红方解码
- 统计口径（3.18 / 66.3% / 23.3% / 24.0% / 20.5% / 23.6% / 272.8% / 16:01）
- 13胜7负、蓝 3胜3负、红 10胜4负
- 表现分等级映射
- 20 场统计 + 5 场展示
- 玩家/英雄/海克斯/排行模板渲染

## 免责声明

- 本插件不是 Riot Games、腾讯或 ARAMKit 的官方产品。
- 隐藏分与表现分由 ARAMKit 提供，插件只做展示、聚合与等级映射。
- 隐藏分不由所展示的近期对局计算；组队匹配会降低准确性。
- 数据仅供参考，请勿用于人身攻击、攀比或其他不当用途。
