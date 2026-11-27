"""AC 逐条测试（#2031 S3-MATCH-021）。

AC1 分位数归一化与 P90 封顶有测试
AC2 贝叶斯平滑在 0 次、3 次、20 次样本下结果正确（测试）
AC3 证据文本由字段值生成且与字段一致（测试）
AC4 样本少于 3 次时不生成响应率理由（测试）
"""

import pytest

from match_factor import (
    MOCK_SITE_DISTRIBUTIONS,
    MockDataAdapter,
    activity_score,
    bayesian_response_rate,
    evidence_text,
    factor_value,
    normalize_p90,
    p90,
    response_reason,
    score_company,
)

SITE = MOCK_SITE_DISTRIBUTIONS


# ---- AC1：分位数归一化与 P90 封顶 ----

def test_p90_of_site_distributions():
    assert p90(SITE["active_days_90d"]) == pytest.approx(55.5)
    assert p90(SITE["checkins_90d"]) == pytest.approx(14.2)
    assert p90(SITE["interactions_90d"]) == pytest.approx(45.5)


def test_normalize_p90_at_cap_is_one():
    assert normalize_p90(55.5, SITE["active_days_90d"]) == pytest.approx(1.0)
    assert normalize_p90(14.2, SITE["checkins_90d"]) == pytest.approx(1.0)
    assert normalize_p90(45.5, SITE["interactions_90d"]) == pytest.approx(1.0)


def test_normalize_p90_above_cap_is_capped_at_one():
    assert normalize_p90(90, SITE["active_days_90d"]) == pytest.approx(1.0)
    assert normalize_p90(30, SITE["checkins_90d"]) == pytest.approx(1.0)
    assert normalize_p90(100, SITE["interactions_90d"]) == pytest.approx(1.0)


def test_normalize_p90_half_cap_is_half():
    assert normalize_p90(27.75, SITE["active_days_90d"]) == pytest.approx(0.5)
    assert normalize_p90(7.1, SITE["checkins_90d"]) == pytest.approx(0.5)
    assert normalize_p90(22.75, SITE["interactions_90d"]) == pytest.approx(0.5)


def test_activity_score_is_mean_of_three_normalized():
    assert activity_score(27.75, 7.1, 22.75, SITE) == pytest.approx(0.5)
    assert activity_score(55.5, 14.2, 45.5, SITE) == pytest.approx(1.0)
    assert activity_score(0, 0, 0, SITE) == pytest.approx(0.0)
    assert activity_score(60, 0, 0, SITE) == pytest.approx(1.0 / 3.0)


def test_normalize_p90_empty_or_zero_distribution_is_zero():
    assert normalize_p90(10, []) == pytest.approx(0.0)
    assert normalize_p90(10, [0, 0, 0]) == pytest.approx(0.0)


def test_normalize_p90_negative_value_rejected():
    with pytest.raises(ValueError):
        normalize_p90(-1, SITE["active_days_90d"])


# ---- AC2：贝叶斯平滑在 0 次、3 次、20 次样本下结果正确 ----

def test_bayesian_zero_samples_is_prior():
    # 0 次样本：(0 + 0.5*5) / (0 + 5) = 0.5
    assert bayesian_response_rate(0, 0) == pytest.approx(0.5)


def test_bayesian_three_samples():
    # 3 次样本全响应：(3 + 2.5) / (3 + 5) = 0.6875
    assert bayesian_response_rate(3, 3) == pytest.approx(0.6875)
    # 3 次样本零响应：(0 + 2.5) / (3 + 5) = 0.3125
    assert bayesian_response_rate(0, 3) == pytest.approx(0.3125)
    # 3 次样本响应 1 次：(1 + 2.5) / (3 + 5) = 0.4375
    assert bayesian_response_rate(1, 3) == pytest.approx(0.4375)


def test_bayesian_twenty_samples():
    # 20 次样本响应 15 次：(15 + 2.5) / (20 + 5) = 0.7
    assert bayesian_response_rate(15, 20) == pytest.approx(0.7)
    # 20 次样本全响应：(20 + 2.5) / (20 + 5) = 0.9
    assert bayesian_response_rate(20, 20) == pytest.approx(0.9)
    # 20 次样本零响应：(0 + 2.5) / (20 + 5) = 0.1
    assert bayesian_response_rate(0, 20) == pytest.approx(0.1)


def test_bayesian_invalid_inputs_rejected():
    with pytest.raises(ValueError):
        bayesian_response_rate(4, 3)  # 响应次数超过收到次数
    with pytest.raises(ValueError):
        bayesian_response_rate(-1, 3)
    with pytest.raises(ValueError):
        bayesian_response_rate(1, -3)


def test_factor_value_weights():
    assert factor_value(0.5, 0.6875) == pytest.approx(0.575)
    assert factor_value(1.0, 0.7) == pytest.approx(0.88)
    assert factor_value(0.0, 0.5) == pytest.approx(0.2)
    assert factor_value(0.0, 0.0) == pytest.approx(0.0)
    assert factor_value(1.0, 1.0) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        factor_value(1.5, 0.5)
    with pytest.raises(ValueError):
        factor_value(0.5, -0.1)


# ---- AC3：证据文本由字段值生成且与字段一致 ----

def test_evidence_text_matches_field_values():
    record = {"active_days_90d": 28, "checkins_90d": 2,
              "interactions_90d": 9, "received_180d": 4,
              "responded_180d": 3}
    lines = evidence_text(record)
    assert lines[0] == "近 90 天小程序活跃 28 天（来源：会员日汇总）"
    assert lines[1] == "近 90 天参加 2 场活动（来源：活动签到）"
    assert lines[2] == "近 90 天有效互动 9 次（来源：互动记录）"
    assert lines[3] == "近 180 天收到 4 次对接，响应 3 次（来源：商机记录）"


def test_evidence_text_numbers_change_with_fields():
    base = {"active_days_90d": 10, "checkins_90d": 1,
            "interactions_90d": 2, "received_180d": 10,
            "responded_180d": 7}
    changed = dict(base, active_days_90d=11, responded_180d=8)
    assert "10 天" in evidence_text(base)[0]
    assert "11 天" in evidence_text(changed)[0]
    assert "响应 7 次" in evidence_text(base)[3]
    assert "响应 8 次" in evidence_text(changed)[3]


# ---- AC4：样本少于 3 次时不生成响应率理由 ----

@pytest.mark.parametrize("received,responded", [(0, 0), (1, 0), (2, 2)])
def test_insufficient_samples_no_response_reason(received, responded):
    assert response_reason(received, responded) is None
    record = {"active_days_90d": 5, "checkins_90d": 1,
              "interactions_90d": 3, "received_180d": received,
              "responded_180d": responded}
    lines = evidence_text(record)
    assert any("响应数据不足" in line for line in lines)
    assert not any("响应率" in line for line in lines)
    result = score_company(record, SITE)
    assert result["insufficient_response_data"] is True
    assert result["response_reason"] is None


def test_sufficient_samples_has_response_reason():
    reason = response_reason(4, 3)
    assert reason is not None
    assert "收到 4 次对接" in reason
    assert "响应 3 次" in reason
    assert "响应率 0.6111" in reason


def test_three_samples_is_sufficient_boundary():
    assert response_reason(3, 3) is not None
    assert response_reason(2, 2) is None


# ---- 端到端：mock 适配器 + 完整打分 ----

def test_mock_adapter_scores_fictional_companies():
    adapter = MockDataAdapter()
    result_a = adapter.score("虚构企业-A")
    assert result_a["activity"] == pytest.approx(0.988639, abs=1e-6)
    assert result_a["response_rate"] == pytest.approx(0.7)
    assert result_a["factor"] == pytest.approx(0.873183, abs=1e-6)
    assert result_a["response_reason"] is not None
    result_c = adapter.score("虚构企业-C")
    assert result_c["factor"] == pytest.approx(0.2)
    assert result_c["insufficient_response_data"] is True
    assert result_c["response_reason"] is None
    assert adapter.score("不存在的企业") is None


def test_mock_adapter_fetch_returns_copy():
    adapter = MockDataAdapter()
    record = adapter.fetch_company_metrics("虚构企业-B")
    assert record["received_180d"] == 3
    record["received_180d"] = 99
    assert adapter.fetch_company_metrics("虚构企业-B")["received_180d"] == 3


def test_score_company_factor_stays_in_unit_interval():
    for received, responded in [(0, 0), (3, 3), (20, 0), (25, 20)]:
        record = {"active_days_90d": 30, "checkins_90d": 8,
                  "interactions_90d": 20, "received_180d": received,
                  "responded_180d": responded}
        result = score_company(record, SITE)
        assert 0.0 <= result["activity"] <= 1.0
        assert 0.0 <= result["response_rate"] <= 1.0
        assert 0.0 <= result["factor"] <= 1.0
