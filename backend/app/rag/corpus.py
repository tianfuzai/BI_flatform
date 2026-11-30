"""知识库语料。

语料不写死在代码里：指标、字段字典、业务规则、常见问题都从库里拼出来，
后台改了指标口径或补了字段说明，检索结果跟着变，避免文档和系统两套口径。
库表不可用时退回内置规则，保证检索链路不中断。
"""

from ..db import db
from . import knowledge


# 兜底规则：knowledge_rule 表为空或不可用时使用
BUSINESS_RULES = [
    {
        "id": "rule_amount_unit",
        "title": "金额与单位",
        "text": "所有金额字段单位为元，展示时按万元换算（除以 10000，保留两位）。成本取 sales_order.cost，只含商品成本，不含运费和营销费用。",
    },
    {
        "id": "rule_time",
        "title": "时间口径",
        "text": "所有时间归属按下单日期 order_date 计算，不使用付款时间。本月指自然月 1 日到今天，近 N 个月含本月。",
    },
    {
        "id": "rule_order_status",
        "title": "订单状态口径",
        "text": "paid 表示已支付，计入销售额和订单量；refund 表示已退款，不计入销售额，但计入退货率分子；pending 表示待支付，所有交易指标都排除。",
    },
    {
        "id": "rule_dimension",
        "title": "分析维度",
        "text": "支持五个分析维度：区域（华东/华北/华南/西南/全国）、渠道（直营门店/电商平台/经销商/大客户）、品类（家用电器/数码配件/家居生活/个护美妆/食品饮料）、部门（五个事业部）、月份。",
    },
]


def build_documents() -> list[dict]:
    """把指标、字段、规则、常见问题拼成可检索的文档列表。"""
    docs: list[dict] = []
    metric_names: dict[str, dict] = {}

    for m in db.query("SELECT * FROM metric WHERE status = 1 ORDER BY id"):
        metric_names[m["code"]] = m
        text = (
            f"指标名称：{m['name']}，指标编码：{m['code']}，所属分类：{m['category']}。\n"
            f"业务定义：{m['definition']}\n计算公式：{m['formula']}\n统计口径：{m['caliber']}\n"
            f"常用叫法：{(m['aliases'] or '').replace('|', '、')}\n"
            f"数据来源表：{m['table_name']}，聚合表达式：{m['expr']}，单位：{m['unit']}。"
        )
        docs.append({
            "id": f"metric:{m['code']}",
            "kind": "metric",
            "code": m["code"],
            "title": f"指标 {m['name']}",
            "text": text,
        })

    for d in db.query("SELECT * FROM data_dictionary ORDER BY id"):
        text = (
            f"数据表 {d['table_name']} 的字段 {d['column_name']}，类型 {d['data_type']}。"
            f"字段含义：{d['comment']}"
        )
        docs.append({
            "id": f"column:{d['table_name']}.{d['column_name']}",
            "kind": "column",
            "code": d["column_name"],
            "title": f"字段 {d['table_name']}.{d['column_name']}",
            "text": text,
        })

    rules = knowledge.list_rules()
    if rules:
        for rule in rules:
            docs.append({
                "id": f"rule:{rule['id']}",
                "kind": "rule",
                "code": str(rule["id"]),
                "title": rule["title"],
                "text": f"{rule['title']}：{rule['content']}",
            })
    else:
        for rule in BUSINESS_RULES:
            docs.append({
                "id": f"rule:{rule['id']}",
                "kind": "rule",
                "code": rule["id"],
                "title": rule["title"],
                "text": f"{rule['title']}：{rule['text']}",
            })

    # 常见问题也进检索：用户问法不完全一样时，能靠问题样例命中对应指标口径
    for item in knowledge.list_faq(limit=50):
        metric = metric_names.get(item.get("metric_code") or "")
        extra = f"。对应指标：{metric['name']}（{metric['code']}）。口径：{metric['caliber']}" if metric else ""
        docs.append({
            "id": f"faq:{item['id']}",
            "kind": "faq",
            "code": item.get("metric_code") or "",
            "title": f"常见问题 {item['question']}",
            "text": f"常见分析问题：{item['question']}{extra}",
        })

    return docs
