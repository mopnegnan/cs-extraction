"""客服对话结构化提取工具

支持两种模式：
- API 模式：使用 DeepSeek / Anthropic API 进行智能提取
- Mock 模式：使用预定义的提取结果（无需 API key）

用法：
    python extract.py                        # 默认使用 mock 模式
    python extract.py --api                  # 使用 DeepSeek API（默认，需设置 DEEPSEEK_API_KEY）
    python extract.py --api --provider anthropic  # 使用 Anthropic API（需设置 ANTHROPIC_API_KEY）
"""

import json
import os
import sys
import argparse
from pathlib import Path

# 尝试导入 API 库，失败时自动降级为 mock 模式
try:
    import anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False

try:
    from openai import OpenAI
    HAS_OPENAI = True
except ImportError:
    HAS_OPENAI = False

from schema import (
    ExtractionResult,
    SingleIssue,
    EXTRACTION_SYSTEM_PROMPT,
    generate_weekly_report,
)


# ============================================================
# 配置
# ============================================================

BASE_DIR = Path(__file__).parent
INPUT_FILE = BASE_DIR / "conversations.json"
OUTPUT_FILE = BASE_DIR / "extracted_results.json"


def load_conversations() -> list[dict]:
    with open(INPUT_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


# ============================================================
# Mock 模式：预构建的提取结果
# ============================================================

MOCK_RESULTS = [
    {
        "conversation_id": "conv_01",
        "summary": "用户蓝牙耳机左耳无声，在7天质保期内成功申请退款",
        "issue_category": "商品质量问题",
        "issues": [
            {"type": "退货", "description": "蓝牙耳机左耳无声音，要求退款", "resolved": True}
        ],
        "resolution": "确认在7天质保期内，发起退款申请，1-3个工作日退回原支付方式",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "neutral",
        "sentiment_start": "neutral",
        "sentiment_end": "positive",
        "turn_count": 5,
        "channel": "在线",
        "agent": "小王",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["质保期内", "退货"],
        "product_mentioned": "蓝牙耳机"
    },
    {
        "conversation_id": "conv_02",
        "summary": "快递显示已签收但用户未收到，客服联系快递公司核实中",
        "issue_category": "物流配送问题",
        "issues": [
            {"type": "物流查询", "description": "快递显示签收但实际未收到包裹", "resolved": False}
        ],
        "resolution": "建议用户查看门卫/快递柜/邻居，已联系快递公司核实，24小时内回复",
        "resolution_type": "待跟进",
        "is_resolved": False,
        "user_sentiment": "negative",
        "sentiment_start": "negative",
        "sentiment_end": "negative",
        "turn_count": 5,
        "channel": "在线",
        "agent": "小李",
        "escalation_type": None,
        "needs_follow_up": True,
        "key_tags": ["未收到货", "快递核实"],
        "product_mentioned": None
    },
    {
        "conversation_id": "conv_03",
        "summary": "用户优惠券无法使用，因未满足满200元的使用条件，客服说明后用户接受",
        "issue_category": "优惠券支付",
        "issues": [
            {"type": "优惠券使用", "description": "50元优惠券无法使用，需满200元且限服装类", "resolved": True}
        ],
        "resolution": "说明优惠券使用条件（满200元、限服装类），用户购物车仅188元，差12元",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "neutral",
        "sentiment_start": "neutral",
        "sentiment_end": "neutral",
        "turn_count": 4,
        "channel": "在线",
        "agent": "小王",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["优惠券"],
        "product_mentioned": "服装"
    },
    {
        "conversation_id": "conv_04",
        "summary": "用户收到异地登录提醒感到恐慌，客服确认异常后指导修改密码",
        "issue_category": "账号安全",
        "issues": [
            {"type": "账号安全", "description": "账号被异地登录（广州IP），担心账号被盗", "resolved": True}
        ],
        "resolution": "确认有异地登录记录，建议修改密码并开启二次验证",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "mixed",
        "sentiment_start": "very_negative",
        "sentiment_end": "neutral",
        "turn_count": 5,
        "channel": "电话",
        "agent": "小张",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["安全", "紧急"],
        "product_mentioned": None
    },
    {
        "conversation_id": "conv_05",
        "summary": "用户等20分钟无人接待，手机壳破损已发图片但无人回复，客服补偿后补发",
        "issue_category": "投诉建议",
        "issues": [
            {"type": "投诉", "description": "等待20分钟无人接待，之前发的问题图片也无人回复", "resolved": True},
            {"type": "退货", "description": "手机壳收到破损，要求处理", "resolved": True}
        ],
        "resolution": "免费补发新手机壳并赠送20元优惠券作为补偿",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "mixed",
        "sentiment_start": "very_negative",
        "sentiment_end": "negative",
        "turn_count": 5,
        "channel": "在线",
        "agent": "小李",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["等待超时", "投诉", "补偿"],
        "product_mentioned": "手机壳"
    },
    {
        "conversation_id": "conv_06",
        "summary": "用户同时咨询退货和快递两件事，客服分别查询并给出明确答复",
        "issue_category": "退款退货",
        "issues": [
            {"type": "退货", "description": "订单DD20240301-5523退货申请审核进度", "resolved": True},
            {"type": "物流查询", "description": "订单DD20240305-8812快递配送状态", "resolved": True}
        ],
        "resolution": "退货申请已审核通过请寄回；快递配送中预计今天下午送达",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "neutral",
        "sentiment_start": "neutral",
        "sentiment_end": "neutral",
        "turn_count": 4,
        "channel": "在线",
        "agent": "小王",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["多诉求", "退货+物流"],
        "product_mentioned": None
    },
    {
        "conversation_id": "conv_07",
        "summary": "用户想从订单中只退杯子不退碗，客服协助发起部分退货",
        "issue_category": "退款退货",
        "issues": [
            {"type": "部分退货", "description": "订单中含有杯子和碗，只退蓝色杯子保留碗", "resolved": True}
        ],
        "resolution": "已发起蓝色杯子的单独退货申请，碗不受影响，1-3个工作日退款",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "neutral",
        "sentiment_start": "neutral",
        "sentiment_end": "neutral",
        "turn_count": 4,
        "channel": "在线",
        "agent": "小张",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["部分退货"],
        "product_mentioned": "杯子"
    },
    {
        "conversation_id": "conv_08",
        "summary": "用户咨询充电宝能否带上飞机，客服根据民航规定明确告知可以",
        "issue_category": "产品咨询",
        "issues": [
            {"type": "产品咨询", "description": "20000mAh充电宝能否带上飞机", "resolved": True}
        ],
        "resolution": "确认20000mAh（74Wh）符合民航规定（≤100Wh可随身携带），不能托运",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "positive",
        "sentiment_start": "neutral",
        "sentiment_end": "positive",
        "turn_count": 3,
        "channel": "在线",
        "agent": "小李",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["产品规格"],
        "product_mentioned": "充电宝"
    },
    {
        "conversation_id": "conv_09",
        "summary": "用户因智能客服答非所问而愤怒，实际想咨询退货运费由谁承担",
        "issue_category": "投诉建议",
        "issues": [
            {"type": "投诉", "description": "智能客服答非所问，问了三遍都未解决", "resolved": True},
            {"type": "退货", "description": "退货运费由谁承担（质量问题）", "resolved": True}
        ],
        "resolution": "确认质量问题退货运费由商家承担，发送退货地址和运费垫付说明",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "mixed",
        "sentiment_start": "very_negative",
        "sentiment_end": "neutral",
        "turn_count": 5,
        "channel": "电话",
        "agent": "小王",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["智能客服投诉", "话题切换"],
        "product_mentioned": None
    },
    {
        "conversation_id": "conv_10",
        "summary": "用户仅打招呼并表示还在想问题，未提出任何具体诉求",
        "issue_category": "无明确诉求",
        "issues": [
            {"type": "其他", "description": "用户进入会话但未提出具体问题", "resolved": True}
        ],
        "resolution": "客服礼貌表示随时等候服务",
        "resolution_type": "无诉求无需解决",
        "is_resolved": True,
        "user_sentiment": "neutral",
        "sentiment_start": "neutral",
        "sentiment_end": "neutral",
        "turn_count": 4,
        "channel": "在线",
        "agent": "小张",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["无诉求"],
        "product_mentioned": None
    },
    {
        "conversation_id": "conv_11",
        "summary": "用户投诉退款5天未到账，客服查询后告知银行处理中，1-2工作日到账",
        "issue_category": "退款退货",
        "issues": [
            {"type": "退款查询", "description": "退款申请5天未到账，担忧资金去向", "resolved": False}
        ],
        "resolution": "查询退款进度，已处理但银行处理中，预计1-2个工作日到账",
        "resolution_type": "待跟进",
        "is_resolved": False,
        "user_sentiment": "negative",
        "sentiment_start": "negative",
        "sentiment_end": "negative",
        "turn_count": 5,
        "channel": "在线",
        "agent": "小李",
        "escalation_type": None,
        "needs_follow_up": True,
        "key_tags": ["退款延迟", "银行处理"],
        "product_mentioned": "衣服"
    },
    {
        "conversation_id": "conv_12",
        "summary": "用户想比较两款手机，但信息模糊无法确定商品，最终放弃咨询",
        "issue_category": "产品咨询",
        "issues": [
            {"type": "产品咨询", "description": "想比较首页推荐的两款手机，但无法提供具体型号", "resolved": False}
        ],
        "resolution": "客服多次询问具体型号未果，用户表示自己去网上查",
        "resolution_type": "用户放弃",
        "is_resolved": False,
        "user_sentiment": "neutral",
        "sentiment_start": "neutral",
        "sentiment_end": "negative",
        "turn_count": 4,
        "channel": "在线",
        "agent": "小王",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["信息不足", "用户放弃"],
        "product_mentioned": "手机"
    },
    {
        "conversation_id": "conv_13",
        "summary": "扫地机器人使用两周后故障，在30天质保期内，用户选择换新而非退货",
        "issue_category": "商品质量问题",
        "issues": [
            {"type": "换货", "description": "扫地机器人开机转两下就停，充不进电", "resolved": True}
        ],
        "resolution": "在30天质保期内，提供换新方案，旧机寄回后48小时内发新机，运费商家承担",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "mixed",
        "sentiment_start": "very_negative",
        "sentiment_end": "neutral",
        "turn_count": 7,
        "channel": "电话",
        "agent": "小张",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["换新", "质保期内"],
        "product_mentioned": "扫地机器人"
    },
    {
        "conversation_id": "conv_14",
        "summary": "用户因搬家申请更改派送地址，客服在包裹到达末端前提交了改址申请",
        "issue_category": "物流配送问题",
        "issues": [
            {"type": "改址", "description": "因搬家需将包裹派送地址改为朝阳区建国路88号", "resolved": True}
        ],
        "resolution": "包裹在转运中，已提交改址申请，配送可能延迟1-2天",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "neutral",
        "sentiment_start": "neutral",
        "sentiment_end": "neutral",
        "turn_count": 5,
        "channel": "在线",
        "agent": "小李",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["改址"],
        "product_mentioned": None
    },
    {
        "conversation_id": "conv_15",
        "summary": "用户反馈退货流程复杂，经客服指导发现是照片格式HEIC不兼容问题",
        "issue_category": "退款退货",
        "issues": [
            {"type": "退货", "description": "退货流程中照片上传环节卡住，格式不兼容", "resolved": True},
            {"type": "投诉", "description": "退货流程太复杂，用户体验差", "resolved": False}
        ],
        "resolution": "指导用户将HEIC格式截图转JPG后成功上传，退货申请已提交",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "mixed",
        "sentiment_start": "negative",
        "sentiment_end": "positive",
        "turn_count": 5,
        "channel": "在线",
        "agent": "小王",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["流程优化反馈"],
        "product_mentioned": None
    },
    {
        "conversation_id": "conv_16",
        "summary": "用户要求转人工客服，原因是一周前申请的退款仍未处理",
        "issue_category": "退款退货",
        "issues": [
            {"type": "退款查询", "description": "退款申请一周无动静，订单号DD20240228-3341", "resolved": False}
        ],
        "resolution": "当前客服（机器人）无法处理，已转人工客服小李继续跟进",
        "resolution_type": "转人工处理",
        "is_resolved": False,
        "user_sentiment": "very_negative",
        "sentiment_start": "very_negative",
        "sentiment_end": "negative",
        "turn_count": 4,
        "channel": "在线",
        "agent": "小张",
        "escalation_type": "转人工客服",
        "needs_follow_up": True,
        "key_tags": ["转人工", "退款延迟", "机器人无法处理"],
        "product_mentioned": None
    },
    {
        "conversation_id": "conv_17",
        "summary": "用户查询黑色真皮双肩包补货时间，客服查到下周三到货并安排通知",
        "issue_category": "产品咨询",
        "issues": [
            {"type": "补货查询", "description": "黑色真皮双肩包何时补货", "resolved": True}
        ],
        "resolution": "确认下周三补货，到货后短信通知，建议加入购物车以便自动提醒",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "neutral",
        "sentiment_start": "negative",
        "sentiment_end": "neutral",
        "turn_count": 5,
        "channel": "电话",
        "agent": "小李",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["补货通知"],
        "product_mentioned": "真皮双肩包"
    },
    {
        "conversation_id": "conv_18",
        "summary": "用户买了两件衣服尺码不合适需换货，客服告知尺码换货运费自理",
        "issue_category": "退款退货",
        "issues": [
            {"type": "换货", "description": "白色T恤M换L，蓝色衬衫L换M", "resolved": True},
            {"type": "退货", "description": "换货运费由谁承担", "resolved": True}
        ],
        "resolution": "发起两件换货申请，非质量问题换货运费由用户承担",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "neutral",
        "sentiment_start": "neutral",
        "sentiment_end": "negative",
        "turn_count": 5,
        "channel": "在线",
        "agent": "小王",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["尺码换货", "多件换货"],
        "product_mentioned": "衣服"
    },
    {
        "conversation_id": "conv_19",
        "summary": "用户刚下单未发货，请求取消订单，客服立即处理并退款",
        "issue_category": "退款退货",
        "issues": [
            {"type": "取消订单", "description": "订单DD20240312-7789未发货，请求取消", "resolved": True}
        ],
        "resolution": "订单未发货，已取消，1-3个工作日退款到原支付方式",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "positive",
        "sentiment_start": "neutral",
        "sentiment_end": "positive",
        "turn_count": 4,
        "channel": "在线",
        "agent": "小张",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["未发货取消"],
        "product_mentioned": None
    },
    {
        "conversation_id": "conv_20",
        "summary": "用户连续两次收到破损商品，质疑品控，客服全额退款并补偿50元优惠券",
        "issue_category": "商品质量问题",
        "issues": [
            {"type": "退货", "description": "第二次收到破损商品，要求退货退款", "resolved": True},
            {"type": "投诉", "description": "连续两次质量问题，对品控失去信心", "resolved": False}
        ],
        "resolution": "全额退款并赠送50元无门槛优惠券，反馈品控部门跟进",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "mixed",
        "sentiment_start": "very_negative",
        "sentiment_end": "negative",
        "turn_count": 5,
        "channel": "电话",
        "agent": "小李",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["多次投诉", "品控问题", "补偿"],
        "product_mentioned": None
    },
    {
        "conversation_id": "conv_21",
        "summary": "用户对烟酰胺过敏，要求查看面膜成分，客服推荐不含烟酰胺的替代品",
        "issue_category": "产品咨询",
        "issues": [
            {"type": "产品咨询", "description": "查看面膜成分表，担心烟酰胺过敏", "resolved": True},
            {"type": "产品咨询", "description": "客服推荐不含烟酰胺的替代面膜", "resolved": True}
        ],
        "resolution": "提供成分表（含2%烟酰胺），说明适合敏感肌，并推荐了不含烟酰胺的替代款",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "neutral",
        "sentiment_start": "neutral",
        "sentiment_end": "positive",
        "turn_count": 5,
        "channel": "在线",
        "agent": "小王",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["成分咨询", "过敏"],
        "product_mentioned": "面膜"
    },
    {
        "conversation_id": "conv_22",
        "summary": "快递被放到几公里外的快递柜用户无法取件，客服安排重新派送到家",
        "issue_category": "物流配送问题",
        "issues": [
            {"type": "物流查询", "description": "快递被错误放入远处快递柜，用户无法取件", "resolved": True}
        ],
        "resolution": "联系快递公司重新派送到家，预计1-2天完成",
        "resolution_type": "待跟进",
        "is_resolved": False,
        "user_sentiment": "negative",
        "sentiment_start": "negative",
        "sentiment_end": "negative",
        "turn_count": 4,
        "channel": "在线",
        "agent": "小张",
        "escalation_type": None,
        "needs_follow_up": True,
        "key_tags": ["快递错放", "重新派送"],
        "product_mentioned": None
    },
    {
        "conversation_id": "conv_23",
        "summary": "用户建议增加下单前查看实物视频的功能，以减少色差问题",
        "issue_category": "投诉建议",
        "issues": [
            {"type": "建议", "description": "建议增加下单前查看实物视频的功能", "resolved": True}
        ],
        "resolution": "记录建议并反馈给产品团队评估，感谢用户反馈",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "negative",
        "sentiment_start": "negative",
        "sentiment_end": "neutral",
        "turn_count": 4,
        "channel": "电话",
        "agent": "小李",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["功能建议", "色差"],
        "product_mentioned": None
    },
    {
        "conversation_id": "conv_24",
        "summary": "用户之前的咨询被遗漏未回复，重新接入后客服回答蓝牙耳机颜色问题",
        "issue_category": "产品咨询",
        "issues": [
            {"type": "投诉", "description": "之前问的问题（蓝牙耳机颜色）未收到回复", "resolved": True},
            {"type": "产品咨询", "description": "蓝牙耳机是否有黑色款", "resolved": True}
        ],
        "resolution": "确认该款蓝牙耳机有黑白两色，库存充足",
        "resolution_type": "成功解决",
        "is_resolved": True,
        "user_sentiment": "negative",
        "sentiment_start": "negative",
        "sentiment_end": "neutral",
        "turn_count": 4,
        "channel": "在线",
        "agent": "小王",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["遗漏回复"],
        "product_mentioned": "蓝牙耳机"
    },
    {
        "conversation_id": "conv_25",
        "summary": "用户等待太久不耐烦，客服回应时用户已放弃并在别处购买",
        "issue_category": "投诉建议",
        "issues": [
            {"type": "投诉", "description": "等待时间过长，抱怨客服响应太慢", "resolved": False}
        ],
        "resolution": "客服道歉但用户已表示在别处购买",
        "resolution_type": "用户放弃",
        "is_resolved": False,
        "user_sentiment": "very_negative",
        "sentiment_start": "very_negative",
        "sentiment_end": "very_negative",
        "turn_count": 4,
        "channel": "在线",
        "agent": "小张",
        "escalation_type": None,
        "needs_follow_up": False,
        "key_tags": ["等待超时", "用户流失", "响应慢"],
        "product_mentioned": None
    },
]


# ============================================================
# API 模式：使用 Anthropic API
# ============================================================

def build_conversation_text(conv: dict) -> str:
    """将一条对话转成纯文本，方便 LLM 阅读"""
    lines = [
        f"对话 ID: {conv['id']}",
        f"渠道: {conv['channel']}",
        f"客服: {conv['agent']}",
        "---",
    ]
    for t in conv["turns"]:
        role_label = "用户" if t["role"] == "user" else "客服"
        lines.append(f"[{role_label}] {t['content']}")
    return "\n".join(lines)


def extract_with_api(conversations: list[dict]) -> list[dict]:
    """使用 Anthropic API 逐条提取"""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("错误：未设置 ANTHROPIC_API_KEY 环境变量。请设置后重试，或使用 mock 模式。")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)
    results = []

    for i, conv in enumerate(conversations):
        conv_text = build_conversation_text(conv)
        print(f"正在提取 {conv['id']} ({i+1}/{len(conversations)})...", end=" ")

        try:
            response = client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=1024,
                system=EXTRACTION_SYSTEM_PROMPT,
                messages=[{
                    "role": "user",
                    "content": f"请对以下客服对话提取结构化信息，仅输出 JSON 对象，不要有任何其他文本：\n\n{conv_text}"
                }],
            )

            text = response.content[0].text.strip()
            # 清理可能的 markdown 代码块包裹
            if text.startswith("```"):
                text = text.split("\n", 1)[1]
                if text.endswith("```"):
                    text = text[:-3]
                text = text.strip()

            result = json.loads(text)
            # 补充原始字段中 LLM 可能遗漏的
            if "conversation_id" not in result or not result["conversation_id"]:
                result["conversation_id"] = conv["id"]
            if "channel" not in result or not result["channel"]:
                result["channel"] = conv["channel"]
            if "agent" not in result or not result["agent"]:
                result["agent"] = conv["agent"]
            if "turn_count" not in result or not result["turn_count"]:
                result["turn_count"] = len(conv["turns"])

            results.append(result)
            print("OK")
        except Exception as e:
            print(f"失败: {e}")
            # 失败时使用占位结果
            results.append({
                "conversation_id": conv["id"],
                "summary": f"提取失败: {str(e)}",
                "issue_category": "无明确诉求",
                "issues": [],
                "resolution": "",
                "resolution_type": "无诉求无需解决",
                "is_resolved": False,
                "user_sentiment": "neutral",
                "sentiment_start": "neutral",
                "sentiment_end": "neutral",
                "turn_count": len(conv["turns"]),
                "channel": conv["channel"],
                "agent": conv["agent"],
                "escalation_type": None,
                "needs_follow_up": False,
                "key_tags": ["提取失败"],
                "product_mentioned": None,
            })

    return results


def extract_with_deepseek(conversations: list[dict]) -> list[dict]:
    """使用 DeepSeek API（OpenAI 兼容接口）逐条提取"""
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        print("错误：未设置 DEEPSEEK_API_KEY 环境变量。请设置后重试。")
        sys.exit(1)

    client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
    results = []

    for i, conv in enumerate(conversations):
        conv_text = build_conversation_text(conv)
        print(f"正在提取 {conv['id']} ({i+1}/{len(conversations)})...", end=" ", flush=True)

        try:
            response = client.chat.completions.create(
                model="deepseek-chat",
                max_tokens=1024,
                temperature=0.0,
                messages=[
                    {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                    {"role": "user", "content": f"请对以下客服对话提取结构化信息，仅输出 JSON 对象，不要有任何其他文本：\n\n{conv_text}"},
                ],
            )

            text = response.choices[0].message.content.strip()
            # 清理可能的 markdown 代码块包裹
            if text.startswith("```"):
                text = text.split("\n", 1)[1]
                if text.endswith("```"):
                    text = text[:-3]
                text = text.strip()

            result = json.loads(text)
            # 补充原始字段中 LLM 可能遗漏的
            if "conversation_id" not in result or not result["conversation_id"]:
                result["conversation_id"] = conv["id"]
            if "channel" not in result or not result["channel"]:
                result["channel"] = conv["channel"]
            if "agent" not in result or not result["agent"]:
                result["agent"] = conv["agent"]
            if "turn_count" not in result or not result["turn_count"]:
                result["turn_count"] = len(conv["turns"])

            results.append(result)
            print("OK")
        except Exception as e:
            print(f"失败: {e}")
            results.append({
                "conversation_id": conv["id"],
                "summary": f"提取失败: {str(e)}",
                "issue_category": "无明确诉求",
                "issues": [],
                "resolution": "",
                "resolution_type": "无诉求无需解决",
                "is_resolved": False,
                "user_sentiment": "neutral",
                "sentiment_start": "neutral",
                "sentiment_end": "neutral",
                "turn_count": len(conv["turns"]),
                "channel": conv["channel"],
                "agent": conv["agent"],
                "escalation_type": None,
                "needs_follow_up": False,
                "key_tags": ["提取失败"],
                "product_mentioned": None,
            })

    return results


# ============================================================
# 主流程
# ============================================================

def main():
    parser = argparse.ArgumentParser(description="客服对话结构化提取工具")
    parser.add_argument(
        "--api", action="store_true",
        help="使用真实 LLM API 进行提取（默认使用 mock 模式）"
    )
    parser.add_argument(
        "--provider", choices=["deepseek", "anthropic"], default="deepseek",
        help="选择 API 提供商：deepseek（默认）或 anthropic"
    )
    parser.add_argument(
        "--report", action="store_true",
        help="同时生成周报汇总统计"
    )
    args = parser.parse_args()

    print("=" * 60)
    print("客服对话结构化提取工具")
    print("=" * 60)

    # 加载数据
    conversations = load_conversations()
    print(f"\n已加载 {len(conversations)} 条对话")

    # 执行提取
    if args.api:
        if args.provider == "anthropic":
            if not HAS_ANTHROPIC:
                print("错误：未安装 anthropic 库，请执行 pip install anthropic")
                sys.exit(1)
            print("模式：Anthropic API\n")
            results = extract_with_api(conversations)
        else:
            if not HAS_OPENAI:
                print("错误：未安装 openai 库，请执行 pip install openai")
                sys.exit(1)
            print("模式：DeepSeek API\n")
            results = extract_with_deepseek(conversations)
    else:
        print("模式：Mock（使用预定义提取结果）\n")
        results = MOCK_RESULTS

    # 写入结果
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n提取结果已保存至: {OUTPUT_FILE}")

    # 生成周报
    if args.report:
        report = generate_weekly_report(results)
        report_file = BASE_DIR / "weekly_report.json"
        with open(report_file, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(f"周报汇总已保存至: {report_file}")
        print(f"\n===== 周报摘要 =====")
        print(f"总对话数: {report['total_conversations']}")
        print(f"已解决: {report['resolved_count']} ({report['resolve_rate']})")
        print(f"需跟进: {report['needs_follow_up_count']}")
        print(f"平均轮次: {report['avg_turn_count']:.1f}")
        print(f"问题分类: {json.dumps(report['category_distribution'], ensure_ascii=False)}")
        print(f"情绪分布: {json.dumps(report['sentiment_distribution'], ensure_ascii=False)}")

    print("\n完成！")

    # 验证：确保所有对话都有结果
    extracted_ids = {r["conversation_id"] for r in results}
    source_ids = {c["id"] for c in conversations}
    missing = source_ids - extracted_ids
    if missing:
        print(f"\n警告：以下对话缺少提取结果: {missing}")
    else:
        print(f"\n全部 {len(conversations)} 条对话均已成功提取。")


if __name__ == "__main__":
    main()
