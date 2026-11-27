# ACCEPTANCE-EVIDENCE.md — #2031 验收证据（逐字内联）

样品仓：https://github.com/AWKN-Lab/clawhunt-2031-activity-response-factor
一键复跑：`bash setup.sh` → `SELFTEST: PASS`

## AC1：分位数归一化与 P90 封顶有测试

- 本会所虚构分布的 P90（线性插值）：活跃天数 55.5、签到 14.2、互动 45.5。
- `normalize_p90(55.5, days_site)` = 1.0；`normalize_p90(90, days_site)` = 1.0
  （高于 P90 被封顶）；`normalize_p90(27.75, days_site)` = 0.5。
- `activity_score(27.75, 7.1, 22.75, SITE)` = 0.5；
  `activity_score(60, 0, 0, SITE)` = 0.333333（三项之一满分、其余为 0）。
- 夹具：`tests/fixtures.json` 共 12 条（F01–F12），
  `tests/test_fixtures.py` 逐条参数化断言活跃度、响应率、因子值，24 项全过。
- 变异 M1（P90 封顶取消，`min(value, cap)` 改 `value`）：
  `test_normalize_p90_above_cap_is_capped_at_one` 变红，1 failed。

## AC2：贝叶斯平滑在 0 次、3 次、20 次样本下结果正确（测试）

- `bayesian_response_rate(0, 0)` = 0.5（先验 0.5，强度 5）。
- `bayesian_response_rate(3, 3)` = 0.6875；
  `bayesian_response_rate(0, 3)` = 0.3125；
  `bayesian_response_rate(1, 3)` = 0.4375。
- `bayesian_response_rate(15, 20)` = 0.7；
  `bayesian_response_rate(20, 20)` = 0.9；
  `bayesian_response_rate(0, 20)` = 0.1。
- 测试：`tests/test_ac.py::test_bayesian_zero_samples_is_prior`、
  `test_bayesian_three_samples`、`test_bayesian_twenty_samples` 全过。
- 变异 M2（贝叶斯先验 `_PRIOR = 0.5` 改 0.0）：
  `test_bayesian_zero_samples_is_prior` 变红，1 failed
  （0 次样本平滑值由 0.5 变 0.0）。

## AC3：证据文本由字段值生成且与字段一致（测试）

- 字段 {active_days_90d: 28, checkins_90d: 2, interactions_90d: 9,
  received_180d: 4, responded_180d: 3} 生成的证据文本：
  - 「近 90 天小程序活跃 28 天（来源：会员日汇总）」
  - 「近 90 天参加 2 场活动（来源：活动签到）」
  - 「近 90 天有效互动 9 次（来源：互动记录）」
  - 「近 180 天收到 4 次对接，响应 3 次（来源：商机记录）」
- 字段值一变、文本数字跟着变（`test_evidence_text_numbers_change_with_fields`）。
- 12 条夹具逐条断言证据行数字与字段一致（`test_fixture_evidence_matches_fields`）。

## AC4：样本少于 3 次时不生成响应率理由（测试）

- 0 / 1 / 2 次样本：`response_reason` 均为 None；证据行写
  「响应数据不足（近 180 天仅收到 N 次对接，样本少于 3 次）」，
  且不含「响应率」字样。
- 3 次样本为边界：`response_reason(3, 3)` 有理由，
  「近 180 天收到 3 次对接，响应 3 次，响应率 0.6875（贝叶斯平滑，先验 0.5，强度 5）」。
- 测试：`test_insufficient_samples_no_response_reason`（3 个参数化用例）、
  `test_sufficient_samples_has_response_reason`、
  `test_three_samples_is_sufficient_boundary` 全过。

## 测试总览

- pytest：47 passed in 0.16s（12 条夹具参数化 24 项 + AC/边界/mock/端到端 23 项）。
- 变异自证：MUTATION CHECK: PASS（M1、M2 各 1 failed；A/C 相原样各 47 passed；
  `__init__.py` SHA256 变异前后一致）。
- MANIFEST：`sha256sum -c MANIFEST.sha256` 全 OK。
- bash setup.sh：SELFTEST: PASS。
