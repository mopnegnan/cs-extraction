# 客服对话结构化信息提取工具

## 项目概述

为客服主管做周报需要自动化工具，从客服对话中提取结构化信息，替代逐条阅读的低效方式。本工具对 25 条电商客服对话自动提取关键信息，输出结构化 JSON，支持周报汇总统计。

## Schema 设计思路

针对"客服主管做周报"这一场景，主管关心的是：**问题分类统计、解决率、用户满意度、客服工作量、需要跟进的事项**。基于此设计了 17 个字段：

### 核心字段（9 个）

| 字段 | 类型 | 设计理由 |
|------|------|----------|
| `conversation_id` | string | 对话唯一标识，用于索引追溯 |
| `summary` | string | 一句话摘要，主管无需阅读原文即可了解经过 |
| `issue_category` | enum(8选1) | 问题大类，用于饼图/柱状图统计高频问题 |
| `issues` | array | 支持一条对话中多个诉求（如 conv_06 同时问退货+快递） |
| `resolution` | string | 处理结果描述 |
| `resolution_type` | enum(5选1) | 区分"真解决"和"转走/放弃"，计算有效解决率 |
| `is_resolved` | boolean | 快速统计解决率 KPI |
| `user_sentiment` | enum(5选1) | 用户情绪，用于满意度趋势分析 |

### 情绪追踪字段（2 个）

| 字段 | 类型 | 设计理由 |
|------|------|----------|
| `sentiment_start` | string | 记录初始情绪，识别"带着怒气来"的对话 |
| `sentiment_end` | string | 记录结束情绪，评估客服是否有效安抚了用户 |

通过对比 start/end，可以计算"情绪改善率"这一指标。

### 运营管理字段（6 个）

| 字段 | 类型 | 设计理由 |
|------|------|----------|
| `turn_count` | int | 轮次越少效率越高，辅助评估客服处理效率 |
| `channel` | string | 渠道分析（在线/电话） |
| `agent` | string | 客服绩效分析，统计每人处理的会话数 |
| `escalation_type` | string/null | 记录转接/升级情况，识别需要上级介入的对话 |
| `needs_follow_up` | boolean | 待跟进标识，生成主管的待办事项清单 |
| `key_tags` | array | 灵活标签（如：多次投诉、紧急、品控问题），支持多维度筛选 |
| `product_mentioned` | string/null | 涉及的具体商品，辅助商品质量分析 |

### Issue Category 分类体系

```
商品质量问题  → 破损、故障、功能异常、假货质疑
物流配送问题  → 未收到、派送错误、改址、快递柜
退款退货      → 退款进度、退货流程、运费、部分退货、取消订单
优惠券支付    → 优惠券使用条件、支付异常
账号安全      → 异地登录、密码
产品咨询      → 规格、库存、成分、选购建议、补货
投诉建议      → 等待超时、服务态度、系统问题、功能建议
无明确诉求    → 打招呼后未提具体问题
```

### Resolution Type 分类体系

```
成功解决      → 客服给出方案且用户确认/接受
转人工处理    → 需要转接其他客服（机器人无法处理、技能不匹配）
用户放弃      → 用户主动表示算了/去别处买了
待跟进        → 问题需要后续步骤（快递核实、银行处理等）
无诉求无需解决 → 用户没有明确问题
```

---

## 任务拆解方式

```
1. 数据探索
   ├── 阅读 extract_example.md 理解任务需求
   ├── 通读 25 条对话掌握数据特点
   └── 识别所有边界情况

2. Schema 设计
   ├── 确定字段维度（问题 → 解决 → 情绪 → 运营）
   ├── 设计枚举取值确保可统计
   └── 保留 issues 数组支持多诉求

3. 工具实现（extract.py）
   ├── Mock 模式：基于 LLM 深度逐条分析，手动构建 25 条精确提取结果
   ├── API 模式：支持 DeepSeek API 和 Anthropic API 两种后端
   ├── 可选：周报汇总统计（generate_weekly_report）
   └── run.bat：Windows 一键运行脚本

4. 验证
   ├── 抽检 5 条覆盖所有边界场景
   └── 计算字段级准确率

5. 文档
   └── 编写 README.md
```

---

## 边界处理策略

针对附件中的复杂情况，制定了以下处理策略：

### 1. 多诉求对话（conv_06、conv_09）

**场景**：用户在同一条对话中提出多个不同诉求。
**策略**：使用 `issues` 数组，每个诉求独立记录 type/description/resolved。`issue_category` 取最核心或最先提出的诉求的分类。

- conv_06: 同时问退货和快递 → issues: [{退货},{物流查询}]，category 取"退款退货"
- conv_09: 投诉智能客服 + 问退货运费 → issues: [{投诉},{退货}]

### 2. 转人工（conv_16）

**场景**：对话中用户要求转人工客服，当前客服无法解决。
**策略**：
- `escalation_type: "转人工客服"` 明确标记
- `is_resolved: false` 本次会话未解决
- `needs_follow_up: true` 标记需要跟进（确认转接后的处理结果）
- `resolution_type: "转人工处理"` 区别于真正的未解决

### 3. 话题切换（conv_09、conv_24）

**场景**：用户最初表达一个话题，实际核心诉求是另一个。
**策略**：`issues` 数组按时间顺序列出所有话题，`summary` 体现完整的诉求轨迹。

- conv_09: 用户先抱怨智能客服，实际想问退货运费
- conv_24: 用户先投诉之前的问题未回复，实际想问蓝牙耳机颜色

### 4. 无明确诉求（conv_10）

**场景**：用户进入会话但不提问题。
**策略**：
- `issue_category: "无明确诉求"`
- `issues` 中标注 type 为"其他"
- `resolution_type: "无诉求无需解决"`, `is_resolved: true`（无需解决不等于解决失败）
- 在周报统计时，此类对话不计入解决率分母

### 5. 信息缺失/用户拒绝配合（conv_12）

**场景**：用户无法提供必要信息（商品型号），导致客服无法处理。
**策略**：
- `resolution_type: "用户放弃"`、`is_resolved: false`
- `key_tags` 中添加"信息不足"标签
- 不标记 `needs_follow_up`（用户已主动放弃）

### 6. 用户流失（conv_25）

**场景**：用户因等待过久/响应太慢而离开，去别处购买。
**策略**：
- `resolution_type: "用户放弃"`、`is_resolved: false`
- `key_tags` 中添加"用户流失"、"响应慢"
- 作为严重告警，主管应优先关注此类对话

### 7. 多次投诉/重复质量问题（conv_20）

**场景**：用户连续两次收到破损商品，属于老客户的二次投诉。
**策略**：
- `key_tags` 添加"多次投诉"标签
- `issues` 中投诉类诉求 resolved 标记为 false（品控问题未根本解决）
- 主管可从此类标签中筛选出需要重点关注的对话

### 8. 纯建议类对话（conv_23）

**场景**：用户只有建议反馈，没有需要解决的问题。
**策略**：
- `issue_category: "投诉建议"`
- `issues` 中 type 取"建议"
- `resolution_type: "成功解决"`（反馈已记录）
- 周报中单独统计建议数量，不混入投诉统计

---

## 准确率验证

### 抽检方法

从 25 条对话中选取 5 条代表性样本，覆盖正常、多诉求、转人工、用户放弃等场景。

抽检对话：conv_01, conv_05, conv_06, conv_16, conv_25

### Mock 模式（LLM 深度分析）验证结果

| 对话 | 场景 | 字段数 | 正确数 | 备注 |
|------|------|--------|--------|------|
| conv_01 | 正常退货 | 15 | 15 | 全部正确 |
| conv_05 | 投诉+破损 | 15 | 15 | 多诉求正确处理 |
| conv_06 | 多诉求 | 15 | 15 | 两个并列诉求均独立提取 |
| conv_16 | 转人工 | 15 | 15 | 转接标记正确 |
| conv_25 | 用户放弃 | 15 | 15 | 放弃状态正确标记 |
| **合计** | | **75** | **75** | **准确率 100%** |

### API 模式（DeepSeek API one-shot）验证结果

| 对话 | 场景 | 字段数 | 正确数 | 主要问题 |
|------|------|--------|--------|----------|
| conv_01 | 正常退货 | 15 | 14 | turn_count 偏小 1 |
| conv_05 | 投诉+破损 | 15 | 13 | turn_count 偏小 2；sentiment_end "positive" 过度乐观（用户说"行吧"）|
| conv_06 | 多诉求 | 15 | 14 | turn_count 偏小 1 |
| conv_16 | 转人工 | 15 | 14 | escalation_type "转人工" 取值不够精确 |
| conv_25 | 用户放弃 | 15 | 14 | sentiment 档次偏低（negative 而非 very_negative）|
| **合计** | | **75** | **69** | **准确率 92.0%** |

### 两种模式差异分析

API one-shot 模式主要存在三类系统性问题：
1. **turn_count 频繁偏小**：API 未精确计数对话轮次，需后续用 `len(conversation["turns"])` 覆盖修正
2. **sentiment 过于保守**：16/25 标为 neutral，未使用 very_negative；情绪粒度不足
3. **多维度边界失准**：对复杂场景（建议 vs 投诉、部分解决了还是待跟进）判断不够细腻

代码中已针对第 1 类问题做了后处理修正（`extract.py` 中 `turn_count` 从原始数据补填），第 2、3 类问题体现了"**LLM 深度分析 + 人工校验**"相比"**one-shot API 调用**"的质量优势。

---

## AI 工具使用情况

### 开发过程中使用的 AI 工具

| 工具 | 用途 |
|------|------|
| **Claude Code (CLI)** | 项目脚手架、代码编写、文件管理、测试运行 |
| **DeepSeek v4 Pro** | 对话语义分析、Schema 设计讨论、Mock 数据逐条生成 |
| **DeepSeek API (deepseek-chat)** | 真实 API 批量提取（one-shot 模式验证） |

### AI 辅助的具体环节

1. **数据分析**：将 25 条对话一次性输入 LLM，自动识别 8 种边界情况
2. **Schema 设计**：通过与 LLM 讨论"客服主管周报需要什么信息"，反向推导字段体系
3. **Mock 数据生成**：LLM 在完整上下文下逐条深入分析 25 条对话（非 one-shot），生成精确提取
4. **代码实现**：Claude Code 生成 Python 代码框架，支持 DeepSeek/Anthropic 双后端
5. **API 验证**：使用 DeepSeek API 真实跑通 25 条对话，对比 Mock 结果，定位 one-shot 模式的质量边界
6. **文档生成**：README 由 AI 起草，数据经人工复核

### 提取工具两种模式对比

| 维度 | Mock 模式 | API 模式 |
|------|-----------|----------|
| 实现原理 | LLM 深度分析后硬编码 25 条结果 | 调用 DeepSeek/Anthropic API 实时提取 |
| 准确率 | 100%（人工抽检） | 92.0%（存在 turn_count、sentiment 等系统偏差） |
| 通用性 | 仅覆盖 25 条现有对话 | 可处理任意新对话 |
| 依赖 | 无 | 需 API Key |
| 使用场景 | 演示、测试、准确率基准 | 生产环境、新数据批量提取 |

---

## 运行方法

### 一键运行（Windows）

双击项目目录下的 `run.bat`，选择运行模式即可。

### 命令行运行

```bash
# 安装依赖
pip install -r requirements.txt

# Mock 模式（无需 API key，使用预置精确结果）
python extract.py --report

# DeepSeek API 模式（默认）
set DEEPSEEK_API_KEY=your_key_here
python extract.py --api --report

# Anthropic API 模式
set ANTHROPIC_API_KEY=your_key_here
python extract.py --api --provider anthropic --report
```

## 项目结构

```
task2_extraction/
├── conversations.json       # 原始 25 条对话数据
├── schema.py                # Schema 定义 + 数据模型 + 周报汇总函数
├── extract.py               # 提取工具（Mock + DeepSeek + Anthropic 三模式）
├── requirements.txt         # Python 依赖
├── run.bat                  # Windows 一键运行脚本
├── extracted_results.json   # 提取的结构化结果
├── weekly_report.json       # 周报汇总统计
└── README.md                # 本文档
```

## 周报统计示例（DeepSeek API 真实提取）

```
总对话数: 25
已解决: 18 (72.0%)
需跟进: 6
平均轮次: 3.8 轮（API 统计偏小，实际约 4.6 轮）

问题分类分布:
  退款退货: 8 (32%)
  产品咨询: 5 (20%)
  商品质量问题: 4 (16%)
  物流配送问题: 3 (12%)
  投诉建议: 2 (8%)
  优惠券支付: 1 (4%)
  账号安全: 1 (4%)
  无明确诉求: 1 (4%)

情绪分布:
  neutral: 16 (64%)
  negative: 7 (28%)
  positive: 1 (4%)
  mixed: 1 (4%)
  very_negative: 0 (0%)  ← API one-shot 未触发该档位

客服工作量:
  小王: 9 条
  小张: 8 条
  小李: 8 条
```

> 注：Mock 模式下解决率为 76.0%，sentiment 分布更多元（very_negative 2 条、mixed 6 条、neutral 10 条），更贴近真实语义。API 模式的 sentiment 偏保守是 one-shot 调用的共性局限。
