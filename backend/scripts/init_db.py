"""初始化数据库：建表 + 灌演示数据。

用法（在项目根目录执行）：
    python -m backend.scripts.init_db            # 建表并灌数据（已有数据则跳过）
    python -m backend.scripts.init_db --reset    # 删掉旧库重新来

演示数据是脚本按固定随机种子生成的，每次重建结果一致，方便测试用例对账。
"""

import random
import sys
from datetime import date, datetime, timedelta

from backend.app.config import BASE_DIR, DB_DIR
from backend.app.db import db
from backend.app.security import hash_password

SCHEMA_FILE = BASE_DIR / "db" / "schema.sql"

RNG = random.Random(20261128)

ENTERPRISE = {
    "name": "星辰零售集团有限公司",
    "code": "ENT001",
    "industry": "零售连锁",
    "contact": "王海 13800001111",
}

DEPARTMENTS = [
    # (id, 名称, 编码, 负责人, 区域, 权重)
    (1, "华东事业部", "D01", "陈明", "华东", 0.28),
    (2, "华北事业部", "D02", "李静", "华北", 0.22),
    (3, "华南事业部", "D03", "周涛", "华南", 0.20),
    (4, "电商事业部", "D04", "赵倩", "全国", 0.20),
    (5, "西南事业部", "D05", "孙磊", "西南", 0.10),
]

CHANNELS = ["直营门店", "电商平台", "经销商", "大客户"]

CATEGORIES = [
    # (品类, 权重, 单价下限, 单价上限)
    ("家用电器", 0.30, 800, 6000),
    ("数码配件", 0.25, 120, 1500),
    ("家居生活", 0.20, 80, 900),
    ("个护美妆", 0.15, 60, 600),
    ("食品饮料", 0.10, 20, 300),
]

PRODUCTS = {
    "家用电器": ["变频空调", "对开门冰箱", "滚筒洗衣机", "扫地机器人", "空气净化器"],
    "数码配件": ["蓝牙耳机", "机械键盘", "移动电源", "无线鼠标", "智能手环"],
    "家居生活": ["四件套", "收纳柜", "不粘锅套装", "落地灯", "乳胶枕"],
    "个护美妆": ["保湿面霜", "洁面乳", "防晒喷雾", "口红礼盒", "洗发水套装"],
    "食品饮料": ["坚果礼盒", "咖啡豆", "气泡水", "进口牛奶", "茶叶礼盒"],
}

# 季节系数：1 月年货、6 月 618、11 月双十一
SEASON = {1: 1.15, 2: 0.80, 3: 0.95, 4: 0.95, 5: 1.00, 6: 1.25,
          7: 0.90, 8: 0.95, 9: 1.00, 10: 1.05, 11: 1.45, 12: 1.20}

METRICS = [
    {
        "code": "gmv",
        "name": "销售额",
        "category": "交易",
        "expr": "SUM(amount)",
        "table_name": "sales_order",
        "base_where": "status = 'paid'",
        "unit": "元",
        "definition": "统计周期内已完成订单的成交金额合计，是平台最核心的交易规模指标。",
        "formula": "销售额 = Σ 订单金额（仅 status = paid 的订单）",
        "caliber": "按订单下单日期 order_date 归属统计期；未支付(pending)与已退款(refund)订单不计入；金额为含税成交价，单位元。",
        "aliases": "销售额|GMV|营收|销售收入|成交额|业绩|卖了多少",
        "dims": "month|region|channel|category|department",
    },
    {
        "code": "orders",
        "name": "订单量",
        "category": "交易",
        "expr": "COUNT(DISTINCT order_no)",
        "table_name": "sales_order",
        "base_where": "status = 'paid'",
        "unit": "单",
        "definition": "统计周期内完成支付的订单笔数，同一订单号只计一次。",
        "formula": "订单量 = COUNT(DISTINCT 订单号)，仅统计 status = paid",
        "caliber": "按 order_date 归属；一个订单可能拆多个商品行，所以要去重计数。",
        "aliases": "订单量|单量|订单数|成交单数|多少单",
        "dims": "month|region|channel|category|department",
    },
    {
        "code": "aov",
        "name": "客单价",
        "category": "交易",
        "expr": "SUM(amount) / COUNT(DISTINCT order_no)",
        "table_name": "sales_order",
        "base_where": "status = 'paid'",
        "unit": "元",
        "definition": "平均每笔订单的成交金额，反映用户的单次购买力。",
        "formula": "客单价 = 销售额 / 订单量",
        "caliber": "分子分母口径必须一致，都取 status = paid；订单量按订单号去重。",
        "aliases": "客单价|平均订单金额|每单金额|平均客单",
        "dims": "month|region|channel|category|department",
    },
    {
        "code": "gross_profit",
        "name": "毛利额",
        "category": "盈利",
        "expr": "SUM(amount - cost)",
        "table_name": "sales_order",
        "base_where": "status = 'paid'",
        "unit": "元",
        "definition": "成交金额扣除商品成本后的差额。",
        "formula": "毛利额 = Σ(订单金额 - 成本)",
        "caliber": "成本取销售明细中的 cost 字段，不含运费与市场费用；仅统计已支付订单。",
        "aliases": "毛利|毛利额|毛利润",
        "dims": "month|region|channel|category|department",
    },
    {
        "code": "gross_margin",
        "name": "毛利率",
        "category": "盈利",
        "expr": "SUM(amount - cost) / SUM(amount)",
        "table_name": "sales_order",
        "base_where": "status = 'paid'",
        "unit": "%",
        "definition": "毛利额占销售额的比例，用于衡量商品的赚钱能力。",
        "formula": "毛利率 = 毛利额 / 销售额 × 100%",
        "caliber": "分母为销售额，口径与销售额指标一致；结果以小数存储，展示时乘 100。",
        "aliases": "毛利率|利润率|毛利占比",
        "dims": "month|region|channel|category|department",
    },
    {
        "code": "refund_rate",
        "name": "退货率",
        "category": "质量",
        "expr": "SUM(CASE WHEN status = 'refund' THEN 1 ELSE 0 END) * 1.0 / COUNT(*)",
        "table_name": "sales_order",
        "base_where": "status <> 'pending'",
        "unit": "%",
        "definition": "退款订单占已成交订单（含退款）的比例。",
        "formula": "退货率 = 退款订单数 / 非待支付订单数 × 100%",
        "caliber": "分母排除 pending（还没付钱的不算退货基数）；按订单行计数，与订单量口径略有差异，解释时要说明。",
        "aliases": "退货率|退款率|退货比例",
        "dims": "month|region|channel|category|department",
    },
    {
        "code": "active_customers",
        "name": "活跃客户数",
        "category": "客户",
        "expr": "COUNT(DISTINCT customer)",
        "table_name": "sales_order",
        "base_where": "status = 'paid'",
        "unit": "人",
        "definition": "统计周期内至少有一笔已支付订单的客户数量。",
        "formula": "活跃客户数 = COUNT(DISTINCT 客户编号)",
        "caliber": "客户按 customer 字段去重；同一客户跨区域下单只算一次。",
        "aliases": "客户数|活跃客户|买家数|多少个客户",
        "dims": "month|region|channel|category|department",
    },
    {
        "code": "units",
        "name": "销量",
        "category": "交易",
        "expr": "SUM(quantity)",
        "table_name": "sales_order",
        "base_where": "status = 'paid'",
        "unit": "件",
        "definition": "统计周期内售出的商品件数。",
        "formula": "销量 = Σ 商品数量",
        "caliber": "按订单行数量累加，不区分品类时是全品类合计；仅统计已支付订单。",
        "aliases": "销量|销售件数|件数|卖了多少件",
        "dims": "month|region|channel|category|department",
    },
]

DICTIONARY = [
    ("sales_order", "order_no", "TEXT", "订单号，同一订单多行商品时重复，统计订单量需去重"),
    ("sales_order", "order_date", "TEXT", "下单日期，格式 YYYY-MM-DD，所有时间口径都按它归属"),
    ("sales_order", "department_id", "INTEGER", "所属事业部编号，对应 department.id"),
    ("sales_order", "department_name", "TEXT", "事业部名称，冗余字段，聚合时直接分组"),
    ("sales_order", "region", "TEXT", "销售区域：华东/华北/华南/西南/全国"),
    ("sales_order", "channel", "TEXT", "销售渠道：直营门店/电商平台/经销商/大客户"),
    ("sales_order", "category", "TEXT", "商品品类，共 5 个一级品类"),
    ("sales_order", "product", "TEXT", "商品名称"),
    ("sales_order", "customer", "TEXT", "客户编号，形如 客户0123"),
    ("sales_order", "quantity", "INTEGER", "购买件数"),
    ("sales_order", "unit_price", "REAL", "成交单价（元）"),
    ("sales_order", "amount", "REAL", "订单行成交金额 = 数量 × 单价（元）"),
    ("sales_order", "cost", "REAL", "订单行商品成本（元）"),
    ("sales_order", "status", "TEXT", "订单状态：paid 已支付 / refund 已退款 / pending 待支付"),
    ("sales_target", "month", "TEXT", "目标月份，格式 YYYY-MM"),
    ("sales_target", "target_amount", "REAL", "该部门当月销售目标（元）"),
    ("metric", "expr", "TEXT", "指标聚合表达式，问数生成 SQL 时直接引用"),
    ("metric", "caliber", "TEXT", "指标口径说明，进知识库供检索和大模型参考"),
    ("department", "name", "TEXT", "事业部名称"),
    ("enterprise", "name", "TEXT", "企业名称，多租户隔离依据"),
]


def month_list(start: date, end: date) -> list[tuple[int, int]]:
    items = []
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        items.append((y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return items


def build_orders(today: date) -> tuple[list[tuple], dict]:
    """生成销售明细。返回订单行和各部门月度实际销售额，用来定目标。"""
    months = month_list(date(2025, 1, 1), date(today.year, today.month, 1))
    # 每个月订单量：基础量 × 增长 × 季节系数
    weights = []
    for idx, (y, m) in enumerate(months):
        weights.append(SEASON.get(m, 1.0) * (1 + 0.015 * idx))
    total_weight = sum(weights)
    total_orders = 20000
    counts = [max(80, int(total_orders * w / total_weight)) for w in weights]

    dept_actual: dict[tuple[int, str], float] = {}
    rows: list[tuple] = []
    seq = 0

    for (y, m), count in zip(months, counts):
        days_in_month = 28
        for _ in range(count):
            seq += 1
            day = RNG.randint(1, days_in_month)
            # 当月最后几天不生成，避免未来日期
            if (y, m) == (today.year, today.month) and day > today.day:
                day = RNG.randint(1, today.day)
            order_date = date(y, m, day).isoformat()

            dept = RNG.choices(DEPARTMENTS, weights=[d[5] for d in DEPARTMENTS])[0]
            dept_id, dept_name, _code, _manager, region, _weight = dept

            if dept_name == "电商事业部":
                channel = RNG.choices(["电商平台", "直营门店"], weights=[0.85, 0.15])[0]
            else:
                channel = RNG.choices(CHANNELS, weights=[0.45, 0.15, 0.25, 0.15])[0]

            category, _cw, low, high = RNG.choices(CATEGORIES, weights=[c[1] for c in CATEGORIES])[0]
            product = RNG.choice(PRODUCTS[category])
            unit_price = round(RNG.uniform(low, high), 2)
            quantity = RNG.choices([1, 2, 3, 4, 5], weights=[0.55, 0.22, 0.12, 0.07, 0.04])[0]
            amount = round(unit_price * quantity, 2)
            cost = round(amount * RNG.uniform(0.52, 0.78), 2)

            # 造两个可解释的异常：2026-06 华南冲高、2026-09 华北回落
            if (y, m) == (2026, 6) and region == "华南" and category == "家用电器":
                amount = round(amount * 1.8, 2)
                cost = round(cost * 1.2, 2)
            if (y, m) == (2026, 9) and region == "华北":
                amount = round(amount * 0.55, 2)
                cost = round(cost * 0.75, 2)

            status = RNG.choices(["paid", "refund", "pending"], weights=[0.86, 0.08, 0.06])[0]
            customer = f"客户{RNG.randint(1, 800):04d}"
            order_no = f"SO{y}{m:02d}{day:02d}{seq:06d}"

            rows.append((order_no, order_date, 1, dept_id, dept_name, region, channel,
                         category, product, customer, quantity, unit_price, amount, cost, status))

            if status == "paid":
                key = (dept_id, f"{y}-{m:02d}")
                dept_actual[key] = dept_actual.get(key, 0.0) + amount

    return rows, dept_actual


def build_targets(dept_actual: dict) -> list[tuple]:
    """按实际销售额上下浮动 10% 左右生成目标，保证完成率有高有低。"""
    rows = []
    for (dept_id, month), actual in dept_actual.items():
        target = round(actual * RNG.uniform(0.88, 1.12), 2)
        rows.append((1, dept_id, month, target))
    return rows


def seed(force_reset: bool = False) -> None:
    DB_DIR.mkdir(parents=True, exist_ok=True)

    if force_reset and db.path and db.path.exists():
        db.path.unlink()
        print(f"[reset] 已删除 {db.path}")

    if not db.exists():
        with db.connection() as conn:
            conn.executescript(SCHEMA_FILE.read_text(encoding="utf-8"))
            conn.commit()
        print("[schema] 建表完成")

    existing = db.scalar("SELECT COUNT(*) FROM enterprise")
    if existing:
        print("[skip] 库里已有数据，如需重建请加 --reset")
        return

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    today = date.today()

    # 企业
    db.execute(
        "INSERT INTO enterprise (name, code, industry, contact, status, created_at) VALUES (?,?,?,?,1,?)",
        (ENTERPRISE["name"], ENTERPRISE["code"], ENTERPRISE["industry"], ENTERPRISE["contact"], now),
    )

    # 部门
    db.executemany(
        "INSERT INTO department (enterprise_id, name, code, manager, parent_id, status) VALUES (?,?,?,?,0,1)",
        [(1, d[1], d[2], d[3]) for d in DEPARTMENTS],
    )

    # 用户：admin / analyst / manager，密码统一 123456
    users = [
        ("admin", "系统管理员", "admin", 1, 1),
        ("analyst", "分析师小林", "analyst", 1, 1),
        ("manager", "事业部经理老周", "manager", 1, 3),
    ]
    db.executemany(
        "INSERT INTO user (username, password_hash, display_name, role, enterprise_id, department_id, status, created_at)"
        " VALUES (?,?,?,?,?,?,1,?)",
        [(u, hash_password("123456"), name, role, ent, dept, now) for u, name, role, ent, dept in users],
    )

    # 数据源
    db.executemany(
        "INSERT INTO datasource (enterprise_id, name, type, host, port, db_name, username, status, description, created_at)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        [
            (1, "本地分析库", "sqlite", "", 0, "db/bi.db", "", 1, "演示环境默认数据源，随项目打包", now),
            (1, "生产 MySQL", "mysql", "127.0.0.1", 3306, "bi_platform", "bi_reader", 0,
             "生产只读账号，答辩环境启用", now),
        ],
    )

    # 指标
    db.executemany(
        "INSERT INTO metric (code, name, category, expr, table_name, base_where, unit, definition,"
        " formula, caliber, aliases, dims, status, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,?)",
        [(m["code"], m["name"], m["category"], m["expr"], m["table_name"], m["base_where"],
          m["unit"], m["definition"], m["formula"], m["caliber"], m["aliases"], m["dims"], now)
         for m in METRICS],
    )

    # 数据字典
    db.executemany(
        "INSERT INTO data_dictionary (table_name, column_name, data_type, comment) VALUES (?,?,?,?)",
        DICTIONARY,
    )

    # 销售明细
    print("[data] 正在生成销售明细 ...")
    orders, dept_actual = build_orders(today)
    db.executemany(
        "INSERT INTO sales_order (order_no, order_date, enterprise_id, department_id, department_name,"
        " region, channel, category, product, customer, quantity, unit_price, amount, cost, status)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        orders,
    )
    print(f"[data] 订单行 {len(orders)} 条")

    targets = build_targets(dept_actual)
    db.executemany(
        "INSERT INTO sales_target (enterprise_id, department_id, month, target_amount) VALUES (?,?,?,?)",
        targets,
    )
    print(f"[data] 月度目标 {len(targets)} 条")

    # 字段字典补全到全部 11 张表，并灌入常见问题和口径规则
    from backend.app.rag import knowledge
    knowledge.seed_defaults()
    print("[knowledge] 字段字典、常见问题、业务规则已就绪")

    print("[done] 初始化完成，账号 admin / analyst / manager，密码均为 123456")


def main() -> None:
    reset = "--reset" in sys.argv
    seed(force_reset=reset)


if __name__ == "__main__":
    main()
