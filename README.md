# S3-MATCH-021 会员空间平台 · 打分因子：候选企业的活跃度与对接响应率

ClawHunt #2031 投标样品：`match_factor`，实现活跃度与响应率两个打分因子
及因子值、证据文本输出。纯 Python 标准库实现，无真实接口、无真实数据库、
无网络请求；只用虚构测试数据。

## 一键复跑

```bash
bash setup.sh
```

预期输出：`SELFTEST: PASS`（pytest 全过 + 变异自证 PASS + MANIFEST 全 OK）。
本机实测：Python 3.12.3，pytest 9.2.0，47 passed in 0.16s，
见 `evidence/pytest-20261127.log`。

## 结构

| 位置 | 内容 |
|---|---|
| `src/match_factor/__init__.py` | 因子函数：分位数归一化（P90 封顶）、贝叶斯平滑响应率、因子值、证据文本、mock 数据读取适配器 |
| `tests/fixtures.json` | 12 条虚构企业夹具（F01–F12，含期望活跃度 / 响应率 / 因子值） |
| `tests/test_fixtures.py` | AC1：12 条夹具逐条参数化断言（24 项） |
| `tests/test_ac.py` | AC1–AC4 与边界、mock 适配器、端到端测试（23 项） |
| `scripts/mutation_check.py` | 变异自证：M1 取消 P90 封顶、M2 破坏贝叶斯先验，目标测试必须变红 |
| `scripts/make_manifest.py` | 生成 MANIFEST.sha256 |
| `evidence/` | 原始日志 |

## 规则清单

- **R1 活跃度**：近 90 天小程序活跃天数、活动签到次数、有效互动次数，
  三项各按本会所的分位数归一化（P90 封顶）后取平均。
- **R2 分位数归一化**：P90 为本会所该指标分布的 90 分位数（线性插值）；
  归一化值 = min(值, P90) / P90，P90 为 0 或分布为空时为 0.0。
  本样品虚构分布的 P90：活跃天数 55.5、签到 14.2、互动 45.5。
- **R3 响应率**：近 180 天收到的对接中，候选方在 7 天内确认愿意洽谈的
  比例，用贝叶斯平滑（先验 0.5，强度 5）：
  rate = (responded + 0.5 * 5) / (received + 5)。
- **R4 因子值** = 0.6 * 活跃度 + 0.4 * 响应率。
- **R5 证据文本由字段值生成**：每行写明具体字段、数值与来源，如
  「近 180 天收到 4 次对接，响应 3 次（来源：商机记录）」。
- **R6 样本少于 3 次**时显示「响应数据不足」，并不为响应率生成理由
  （`response_reason` 返回 None）；因子值仍用贝叶斯平滑值计算
  （0 次样本时平滑值即先验 0.5）。

## 对接点（依赖先用接口桩 / mock）

- **S3-TRK（埋点与采集）**：会员日汇总接口提供近 90 天小程序活跃天数
  （`active_days_90d`）。本样品由 `MockDataAdapter` 返回虚构值。
- **S2-CRM（CRM 核心对象）**：提供活动签到次数、有效互动次数、近 180 天
  收到的对接次数与 7 天内确认愿意洽谈的次数。本样品由 mock 返回虚构值。
- 真实对接时把 `MockDataAdapter.fetch_company_metrics` 换成上述两个接口
  的读取适配器，`score_company` 的入参与输出口径不变。

## 验收标准逐条对照

1. **分位数归一化与 P90 封顶有测试**——
   `tests/test_ac.py::test_p90_of_site_distributions`、
   `test_normalize_p90_at_cap_is_one`、
   `test_normalize_p90_above_cap_is_capped_at_one`、
   `test_normalize_p90_half_cap_is_half`、
   `test_activity_score_is_mean_of_three_normalized` 全过；
   12 条夹具逐条断言归一化后的活跃度（`tests/test_fixtures.py`）。
2. **贝叶斯平滑在 0 次、3 次、20 次样本下结果正确（测试）**——
   0 次样本得 0.5；3 次样本全响应得 0.6875、零响应得 0.3125、响应 1 次得
   0.4375；20 次样本响应 15 次得 0.7、全响应得 0.9、零响应得 0.1。
   测试：`test_bayesian_zero_samples_is_prior`、
   `test_bayesian_three_samples`、`test_bayesian_twenty_samples` 全过。
3. **证据文本由字段值生成且与字段一致（测试）**——
   `test_evidence_text_matches_field_values` 逐行断言四行证据文本与字段值
   逐字一致；`test_evidence_text_numbers_change_with_fields` 断言字段值
   一变、文本数字跟着变；12 条夹具逐条断言证据行数字与字段一致。
4. **样本少于 3 次时不生成响应率理由（测试）**——
   0 / 1 / 2 次样本下 `response_reason` 均为 None，证据行写「响应数据不足」，
   且不含「响应率」字样；3 次样本为边界、有理由。
   测试：`test_insufficient_samples_no_response_reason`（3 个参数化用例）、
   `test_three_samples_is_sufficient_boundary` 全过。

## 已知限制

- 分位数归一化用的本会所分布是虚构示例分布（20 家虚构企业）；
  真实上线时分布取自 S3-TRK 会员日汇总与 S2-CRM 的全量本会所数据，
  P90 口径（线性插值）不变。
- 活动签到次数与有效互动次数的 90 天窗口口径以 S3-TRK / S2-CRM
  的实际接口字段为准，mock 暂按任务描述的三项近 90 天口径。
- 样本少于 3 次时因子值仍计入贝叶斯平滑值（0 次样本即先验 0.5），
  仅理由不生成；如买家要求样本不足时因子值另行处理（如只出活跃度分），
  按确认结果调整 `score_company`。
