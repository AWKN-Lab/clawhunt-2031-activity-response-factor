"""夹具参数化测试（#2031 S3-MATCH-021，AC1）。

tests/fixtures.json 共 12 条虚构企业（F01–F12），逐条断言活跃度、
响应率、因子值与样本不足标记；另断言证据文本的数字与字段一致。
"""

import json
from pathlib import Path

import pytest

from match_factor import evidence_text, score_company

_FIXTURES = json.loads(
    (Path(__file__).parent / "fixtures.json").read_text(encoding="utf-8"))
SITE = _FIXTURES["site_distributions"]
CASES = _FIXTURES["fixtures"]


@pytest.mark.parametrize("case", CASES, ids=[c["company_id"] for c in CASES])
def test_fixture_scores_match_expected(case):
    result = score_company(case, SITE)
    assert result["activity"] == pytest.approx(
        case["expected_activity"], rel=1e-6, abs=1e-6)
    assert result["response_rate"] == pytest.approx(
        case["expected_response_rate"], rel=1e-6, abs=1e-6)
    assert result["factor"] == pytest.approx(
        case["expected_factor"], rel=1e-6, abs=1e-6)
    assert result["insufficient_response_data"] is (
        case["expected_insufficient"])


@pytest.mark.parametrize("case", CASES, ids=[c["company_id"] for c in CASES])
def test_fixture_evidence_matches_fields(case):
    lines = evidence_text(case)
    assert f"活跃 {case['active_days_90d']} 天" in lines[0]
    assert f"参加 {case['checkins_90d']} 场活动" in lines[1]
    assert f"有效互动 {case['interactions_90d']} 次" in lines[2]
    if case["expected_insufficient"]:
        assert any("响应数据不足" in line for line in lines)
        assert not any("响应率" in line for line in lines)
    else:
        assert (f"收到 {case['received_180d']} 次对接，"
                f"响应 {case['responded_180d']} 次") in lines[3]


def test_fixture_count_is_twelve():
    assert len(CASES) == 12
