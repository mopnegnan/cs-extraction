"""客服对话结构化提取 - Schema 定义

针对"客服主管做周报"场景设计的字段体系。
每个字段的设计理由见 README.md。
"""
#github
from __future__ import annotations
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


# ============================================================
# 枚举定义
# ============================================================

class IssueCategory(str, Enum):
    """问题大类 —— 用于周报的饼图分类统计"""
    PRODUCT_QUALITY = "商品质量问题"
    LOGISTICS = "物流配送问题"
    REFUND_RETURN = "退款退货"
    COUPON_PAYMENT = "优惠券支付"
    ACCOUNT_SECURITY = "账号安全"
    PRODUCT_INQUIRY = "产品咨询"
    COMPLAINT_SUGGESTION = "投诉建议"
    NO_CLEAR_REQUEST = "无明确诉求"


class ResolutionType(str, Enum):
    """解决类型 —— 用于计算真正的解决率（排除非服务类对话）"""
    RESOLVED = "成功解决"
    TRANSFERRED = "转人工处理"
    USER_ABANDONED = "用户放弃"
    PENDING = "待跟进"
    NO_ISSUE = "无诉求无需解决"


class Sentiment(str, Enum):
    """情绪标签"""
    VERY_NEGATIVE = "very_negative"   # 愤怒、辱骂
    NEGATIVE = "negative"             # 不满、抱怨
    NEUTRAL = "neutral"               # 中性
    POSITIVE = "positive"             # 满意、感谢
    MIXED = "mixed"                   # 情绪波动较大


class EscalationType(str, Enum):
    """升级类型"""
    TRANSFER_TO_HUMAN = "转人工客服"
    TRANSFER_TO_SUPERVISOR = "转主管"
    NONE = "none"


class Channel(str, Enum):
    ONLINE = "在线"
    PHONE = "电话"


# ============================================================
# Schema 定义
# ============================================================

class SingleIssue(BaseModel):
    """单个诉求"""
    type: str = Field(description="诉求类型，如：退货、换货、查询物流、咨询产品等")
    description: str = Field(description="诉求具体描述")
    resolved: bool = Field(description="该诉求是否被解决")


class ExtractionResult(BaseModel):
    """从一条对话中提取的结构化信息"""

    conversation_id: str = Field(description="对话唯一标识")
    summary: str = Field(description="一句话摘要，方便主管快速浏览")
    issue_category: IssueCategory = Field(description="问题大类，用于分类统计")

    # 多诉求支持
    issues: list[SingleIssue] = Field(
        default_factory=list,
        description="所有诉求列表（支持一条对话中多个诉求的场景）"
    )

    # 解决情况
    resolution: str = Field(description="处理结果描述")
    resolution_type: ResolutionType = Field(description="解决类型，用于计算解决率")
    is_resolved: bool = Field(description="核心诉求是否被解决")

    # 情绪分析
    user_sentiment: Sentiment = Field(description="整体情绪")
    sentiment_start: str = Field(description="对话开始时的情绪")
    sentiment_end: str = Field(description="对话结束时的情绪")

    # 基础统计
    turn_count: int = Field(description="对话轮次")
    channel: str = Field(description="渠道：在线/电话")
    agent: str = Field(description="客服姓名")

    # 升级与跟进
    escalation_type: Optional[str] = Field(
        default=None,
        description="升级类型：转人工客服/转主管/无"
    )
    needs_follow_up: bool = Field(
        default=False,
        description="是否需要后续跟进（如待解决、转接后待处理等）"
    )

    # 附加标签
    key_tags: list[str] = Field(
        default_factory=list,
        description="关键标签，如：补充、多次投诉、紧急、建议等"
    )
    product_mentioned: Optional[str] = Field(
        default=None,
        description="对话中涉及的主要商品"
    )


# ============================================================
# System Prompt（用于 LLM 提取）
# ============================================================

EXTRACTION_SYSTEM_PROMPT = """你是一个客服对话分析引擎。你的任务是从电商客服对话中提取结构化信息，用于客服主管的周报。

## 提取规则

1. **issue_category**：从以下类别中选择最贴切的：
   - 商品质量问题：商品破损、故障、功能异常
   - 物流配送问题：未收到货、派送地址、快递柜、配送延迟
   - 退款退货：退款到账、退货流程、运费承担
   - 优惠券支付：优惠券使用、支付问题
   - 账号安全：异地登录、密码修改
   - 产品咨询：商品规格、库存、成分、选购建议
   - 投诉建议：等待时间、服务态度、系统问题、功能建议
   - 无明确诉求：用户打了招呼但没有具体问题

2. **issues 数组**：如果一条对话中有多个诉求（如同时问退货和快递），每个诉求单独列出。
   - type 取值：退货、换货、退款查询、物流查询、产品咨询、优惠券使用、账号安全、投诉、建议、改址、取消订单、部分退货、补货查询、其他
   - resolved 判断：客服有明确解决方案即为 true

3. **resolution_type 判断**：
   - "成功解决"：客服给出了明确方案且用户确认/满意
   - "转人工处理"：需要转接其他客服，当前客服未能解决
   - "用户放弃"：用户主动表示算了/不用了/去别处买了
   - "待跟进"：问题需要后续步骤（如24小时内回复、快递核实中）
   - "无诉求无需解决"：用户没有明确问题

4. **is_resolved**：核心诉求是否被解决。仅当 resolution_type 为 "成功解决" 或 "无诉求无需解决" 时为 true。

5. **user_sentiment**：
   - very_negative：用户明显愤怒、辱骂
   - negative：用户不满、抱怨
   - neutral：中性/例行公事
   - positive：满意、感谢
   - mixed：对话中情绪变化剧烈

6. **sentiment_start / sentiment_end**：记录对话开始和结束时的情绪变化（neutral, positive, negative, very_negative）

7. **key_tags**：额外的关键词标签，如：首次投诉、多次投诉、紧急、VIP、建议、转人工等

8. **escalation_type**：仅当对话包含转接/升级操作时填写；否则为 null。

9. **product_mentioned**：对话中提到的具体商品名称；未提及时为 null。

10. **needs_follow_up**：如果问题未完全解决或需要后续跟进则为 true。

输出格式：对每条对话输出一个 JSON 对象，严格按照以下 schema：
```json
{
  "conversation_id": "string",
  "summary": "string",
  "issue_category": "商品质量问题|物流配送问题|退款退货|优惠券支付|账号安全|产品咨询|投诉建议|无明确诉求",
  "issues": [{"type": "string", "description": "string", "resolved": true|false}],
  "resolution": "string",
  "resolution_type": "成功解决|转人工处理|用户放弃|待跟进|无诉求无需解决",
  "is_resolved": true|false,
  "user_sentiment": "very_negative|negative|neutral|positive|mixed",
  "sentiment_start": "string",
  "sentiment_end": "string",
  "turn_count": number,
  "channel": "string",
  "agent": "string",
  "escalation_type": "string or null",
  "needs_follow_up": true|false,
  "key_tags": ["string"],
  "product_mentioned": "string or null"
}
```"""


# ============================================================
# 周报汇总工具
# ============================================================

def generate_weekly_report(results: list[dict]) -> dict:
    """基于提取结果生成周报汇总统计"""
    total = len(results)
    resolved = sum(1 for r in results if r.get("is_resolved"))
    categories = {}
    sentiments = {}
    agents = {}
    needs_follow_up = sum(1 for r in results if r.get("needs_follow_up"))

    for r in results:
        cat = r.get("issue_category", "未知")
        categories[cat] = categories.get(cat, 0) + 1

        sent = r.get("user_sentiment", "unknown")
        sentiments[sent] = sentiments.get(sent, 0) + 1

        agent = r.get("agent", "未知")
        agents[agent] = agents.get(agent, 0) + 1

    return {
        "period": "本周",
        "total_conversations": total,
        "resolved_count": resolved,
        "resolve_rate": f"{resolved / total * 100:.1f}%" if total else "N/A",
        "needs_follow_up_count": needs_follow_up,
        "category_distribution": categories,
        "sentiment_distribution": sentiments,
        "agent_workload": agents,
        "avg_turn_count": sum(r.get("turn_count", 0) for r in results) / total if total else 0,
    }
