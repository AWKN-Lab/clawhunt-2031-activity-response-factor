"""S3-MATCH-021 打分因子：候选企业的活跃度与对接响应率。

纯 Python 标准库实现，无真实接口、无真实数据库、无网络请求。
依赖 S3-TRK（会员日汇总）与 S2-CRM（CRM 核心对象）处一律用接口桩 /
mock 先行（见 MockDataAdapter），README 写明对接点。

规则（来自任务描述原文）：
- R1 活跃度：近 90 天小程序活跃天数、活动签到次数、有效互动次数，
  三项各按本会所的分位数归一化（P90 封顶）后取平均。
- R2 分位数归一化：P90 为本会所该指标分布的 90 分位数（线性插值）；
  归一化值 = min(值, P90) / P90，P90 为 0 或分布为空时为 0.0。
- R3 响应率：近 180 天收到的对接中，候选方在 7 天内确认愿意洽谈的
  比例，用贝叶斯平滑（先验 0.5，强度 5）：
  rate = (responded + 0.5 * 5) / (received + 5)。
- R4 因子值 = 0.6 * 活跃度 + 0.4 * 响应率。
- R5 证据文本由字段值生成：每行写明具体字段与数值及来源，如
  「近 180 天收到 4 次对接，响应 3 次（来源：商机记录）」。
- R6 样本少于 3 次时显示「响应数据不足」，并不为响应率生成理由；
  因子值仍用贝叶斯平滑值计算（0 次样本时平滑值即先验 0.5），
  但 response_reason 为 None，证据行写「响应数据不足」。

只用虚构测试数据，不含任何真实个人信息或企业信息。
"""

from __future__ import annotations

_PRIOR = 0.5
_STRENGTH = 5
_ACTIVITY_WEIGHT = 0.6
_RESPONSE_WEIGHT = 0.4
_MIN_RESPONSE_SAMPLES = 3

# 本会所三项活跃度指标的虚构分布（20 家虚构企业的分位数口径示例）。
MOCK_SITE_DISTRIBUTIONS = {
    "active_days_90d": [0, 2, 5, 8, 10, 12, 15, 18, 20, 22,
                        25, 28, 30, 35, 40, 45, 50, 55, 60, 65],
    "checkins_90d": [0, 0, 1, 1, 2, 2, 3, 3, 4, 5,
                     5, 6, 7, 8, 9, 10, 12, 14, 16, 20],
    "interactions_90d": [0, 1, 2, 3, 4, 5, 6, 8, 10, 12,
                         15, 18, 20, 25, 30, 35, 40, 45, 50, 60],
}

# 虚构企业 mock 数据（S3-TRK 会员日汇总 + S2-CRM 商机记录的接口桩）。
MOCK_COMPANIES = {
    "虚构企业-A": {"active_days_90d": 55, "checkins_90d": 14,
                 "interactions_90d": 45, "received_180d": 20,
                 "responded_180d": 15},
    "虚构企业-B": {"active_days_90d": 28, "checkins_90d": 7,
                 "interactions_90d": 23, "received_180d": 3,
                 "responded_180d": 3},
    "虚构企业-C": {"active_days_90d": 0, "checkins_90d": 0,
                 "interactions_90d": 0, "received_180d": 0,
                 "responded_180d": 0},
    "虚构企业-D": {"active_days_90d": 90, "checkins_90d": 30,
                 "interactions_90d": 100, "received_180d": 2,
                 "responded_180d": 2},
}


def percentile(values, q):
    """线性插值分位数（q 在 [0, 1] 内）；空分布返回 0.0。"""
    if not values:
        return 0.0
    if not 0.0 <= q <= 1.0:
        raise ValueError("q 必须在 [0, 1] 内")
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = q * (len(ordered) - 1)
    lo = int(rank)
    hi = min(lo + 1, len(ordered) - 1)
    frac = rank - lo
    return float(ordered[lo] + frac * (ordered[hi] - ordered[lo]))


def p90(values):
    """本会所分布的 90 分位数。"""
    return percentile(values, 0.9)


def normalize_p90(value, site_values):
    """R2：分位数归一化（P90 封顶），结果在 [0, 1] 内。"""
    if value < 0:
        raise ValueError("指标值不能为负")
    cap = p90(site_values)
    if cap <= 0:
        return 0.0
    return min(value, cap) / cap


def activity_score(active_days_90d, checkins_90d, interactions_90d,
                   site_distributions):
    """R1：三项各按本会所分位数归一化（P90 封顶）后取平均。"""
    parts = [
        normalize_p90(active_days_90d,
                      site_distributions["active_days_90d"]),
        normalize_p90(checkins_90d,
                      site_distributions["checkins_90d"]),
        normalize_p90(interactions_90d,
                      site_distributions["interactions_90d"]),
    ]
    return sum(parts) / len(parts)


def bayesian_response_rate(responded, received, prior=_PRIOR,
                           strength=_STRENGTH):
    """R3：贝叶斯平滑响应率（先验 0.5，强度 5）。"""
    if received < 0 or responded < 0:
        raise ValueError("对接次数不能为负")
    if responded > received:
        raise ValueError("响应次数不能超过收到次数")
    return (responded + prior * strength) / (received + strength)


def factor_value(activity, response_rate):
    """R4：因子值 = 0.6 * 活跃度 + 0.4 * 响应率。"""
    if not 0.0 <= activity <= 1.0:
        raise ValueError("活跃度必须在 [0, 1] 内")
    if not 0.0 <= response_rate <= 1.0:
        raise ValueError("响应率必须在 [0, 1] 内")
    return _ACTIVITY_WEIGHT * activity + _RESPONSE_WEIGHT * response_rate


def response_reason(received, responded, rate=None):
    """R6：样本少于 3 次时不生成响应率理由，返回 None。

    样本充足时返回由字段值生成的理由文本。
    """
    if received < _MIN_RESPONSE_SAMPLES:
        return None
    if rate is None:
        rate = bayesian_response_rate(responded, received)
    return (f"近 180 天收到 {received} 次对接，响应 {responded} 次，"
            f"响应率 {rate:.4f}（贝叶斯平滑，先验 0.5，强度 5）")


def evidence_text(record):
    """R5/R6：由字段值生成的证据文本行列表。

    每行写明具体字段、数值与来源；样本少于 3 次时响应行写
    「响应数据不足」，且不含响应率理由。
    """
    days = record["active_days_90d"]
    checkins = record["checkins_90d"]
    interactions = record["interactions_90d"]
    received = record["received_180d"]
    responded = record["responded_180d"]
    lines = [
        f"近 90 天小程序活跃 {days} 天（来源：会员日汇总）",
        f"近 90 天参加 {checkins} 场活动（来源：活动签到）",
        f"近 90 天有效互动 {interactions} 次（来源：互动记录）",
    ]
    if received < _MIN_RESPONSE_SAMPLES:
        lines.append(
            f"响应数据不足（近 180 天仅收到 {received} 次对接，"
            f"样本少于 3 次）")
    else:
        lines.append(
            f"近 180 天收到 {received} 次对接，响应 {responded} 次"
            f"（来源：商机记录）")
    return lines


def score_company(record, site_distributions=None):
    """对一家候选企业算完整因子：活跃度、响应率、因子值、证据、理由。"""
    site = site_distributions or MOCK_SITE_DISTRIBUTIONS
    activity = activity_score(
        record["active_days_90d"], record["checkins_90d"],
        record["interactions_90d"], site)
    rate = bayesian_response_rate(
        record["responded_180d"], record["received_180d"])
    result = {
        "activity": activity,
        "response_rate": rate,
        "factor": factor_value(activity, rate),
        "evidence": evidence_text(record),
        "response_reason": response_reason(
            record["received_180d"], record["responded_180d"], rate),
        "insufficient_response_data":
            record["received_180d"] < _MIN_RESPONSE_SAMPLES,
    }
    return result


class MockDataAdapter:
    """数据读取适配器（mock）：S3-TRK 会员日汇总 + S2-CRM 商机记录。

    真实对接点（README 写明）：S3-TRK 的会员日汇总接口提供
    active_days_90d；S2-CRM 提供 checkins_90d / interactions_90d /
    received_180d / responded_180d。mock 只返回虚构企业数据。
    """

    def __init__(self, companies=None, site_distributions=None):
        self._companies = dict(companies if companies is not None
                               else MOCK_COMPANIES)
        self._site = (site_distributions if site_distributions is not None
                      else MOCK_SITE_DISTRIBUTIONS)

    def fetch_company_metrics(self, company_id):
        """取一家虚构企业的原始字段；不存在时返回 None。"""
        record = self._companies.get(company_id)
        return dict(record) if record is not None else None

    def site_distributions(self):
        """取本会所三项指标的分布（分位数归一化口径）。"""
        return {key: list(values)
                for key, values in self._site.items()}

    def score(self, company_id):
        """取数 + 算因子一步到位；不存在的企业返回 None。"""
        record = self.fetch_company_metrics(company_id)
        if record is None:
            return None
        return score_company(record, self._site)


__all__ = [
    "MOCK_COMPANIES",
    "MOCK_SITE_DISTRIBUTIONS",
    "MockDataAdapter",
    "activity_score",
    "bayesian_response_rate",
    "evidence_text",
    "factor_value",
    "normalize_p90",
    "p90",
    "percentile",
    "response_reason",
    "score_company",
]
