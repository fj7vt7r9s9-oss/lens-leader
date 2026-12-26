---
name: lens-leader
description: "领导思路蒸馏与逻辑审计（LENS MVP）：把用户合法持有的领导聊天记录、会议发言、决定文件存入本地证据库，蒸馏条件化决策规律，审计逻辑漏洞，并给出向上协作建议与可验证预测。触发词：蒸馏领导、分析领导思路、领导逻辑漏洞、向上管理档案、LENS、领导A档案。"
---

# LENS 领导蒸馏 MVP

本地证据系统：`scripts/lens.py`（纯标准库，无联网）+ 数据目录 `./lens-data/`
（`lens.sqlite3` 数据库、`sources/` 原文件副本、`inbox/` 待导入材料）。
Muse 负责运行 CLI，用户不需要碰 Python。

## 隐私与边界（硬规则）

- 只用用户合法持有、主动提供的材料；领导一律匿名化（如“领导A”），不存真实姓名、公司敏感数字，除非用户明确要求且确有必要。
- 导入前先提醒脱敏；材料只存本地，不上传任何第三方。
- 结论分五类标注：FACT（原文可查）/ INFERENCE（多证据推断）/ HYPOTHESIS（待验证）/ RECOMMENDATION / UNKNOWN。动机、人格、弱点永远是推断，不许写成事实。
- 不用于骚扰、胁迫、报复、歧视或操纵；策略只做自我保护与专业协作。

## 工作流

1. **入库**：材料放 `./lens-data/inbox/`，运行
   `python3 scripts/lens.py import --db ./lens-data/lens.sqlite3 --leader-id L-1 --path ./lens-data/inbox --speakers 领导A,我`
   （`--speakers` 给已知说话人名单，避免“结论：”这类冒号行被误判为说话人。）
   导入报告里的 skipped 必须向用户说明，不许静默丢弃。
2. **检索**：`search --q 关键词 [--speaker --since --until]`；引用证据时带证据 ID 和原文。
3. **蒸馏规律**：规律是条件化、可证伪的模式，不是人格标签。格式：
   “在【情境】下，倾向【选择】而非【被拒选项】，因为【可观察依据】；例外：【反例】。”
   升级阈值：Candidate ≥1 个独立事件；Provisional ≥3 个独立事件簇、≥2 种情境；
   Verified ≥5 簇、≥3 情境、≥2 个相隔 30 天以上的时间窗、查过反例、无未决重大审查异议。
   同一决策链的多条消息只算一簇。单次行为不许升级成稳定规律。
4. **逻辑审计（六层）**：①命题与概念（定义漂移、偷换）②隐藏前提重建（先重建最强版本再批评，禁止稻草人）
   ③推理结构（前提是否推出结论）④谬误（虚假二分、诉诸权威、循环论证、事后归因、滑坡、以偏概全等）
   ⑤数据陷阱（分母、基率、幸存者偏差、时间窗切换、辛普森悖论、相关≠因果）
   ⑥管理执行层（目标冲突、激励错位、责任无主、口径不一致、员工风险）。
   每条发现给：严重度、原文证据、反方最强辩护、置信度、补救办法。
   区分：目标张力≠逻辑矛盾，讨论≠决定，新信息导致的变更≠前后矛盾。
5. **落库**：decision / rule / prediction / audit 用 `add-record --kind --json 文件` 写入，
   用 `link` 把规律链到 supports/contradicts 证据；写完用 `get-record` 确认，不许声称已保存而未验证。
6. **预测闭环**：重要判断登记为 prediction（到期日、可观察结果、依据规律/证据 ID、替代结果），
   到期用 `verify-prediction` 验证并记录命中情况；命中率用来校准置信度，不许事后改预测。
7. **工作手册输出**：给用户的是可执行建议——他大概率会问什么、汇报前检查清单、禁忌表述、
   提异议的安全说法、什么信号出现时改变策略。每条建议标注依据的规律 ID 和置信度。

## 深度分档

- Quick：单点问题，少量检索，不写新规律，直接答。
- Standard：一个案例的蒸馏+审计，落库更新。
- Deep：跨案例规律升级、反例搜索、替代解释。
- Red Team：专找当前档案的误判——样本偏差、把上级压力误读成个人偏好、把文件措辞误读成本人思路。

## 记录 JSON 模板

- rule: `{"id":"R-000001","leader_id":"L-1","statement":"...","status":"candidate|provisional|verified|refuted","created_at":"ISO时间","supporting_evidence":[],"contradicting_evidence":[],"scope":[],"confidence":0.4,"last_verified_at":null}`
- decision: `{"id":"DEC-000001","leader_id":"L-1","title":"...","claim":"...","status":"proposed|decided|implemented|superseded","created_at":"...","context":"...","assumptions":[],"rationale":"...","owner":null}`
- prediction: `{"id":"P-000001","leader_id":"L-1","prediction":"...","status":"open","created_at":"...","due_by":"...","basis_rule_ids":[],"basis_evidence_ids":[],"outcome_notes":"","verified_at":null}`
- audit: `{"id":"AUD-000001","leader_id":"L-1","target_id":"DEC-000001","target_kind":"decision","created_at":"...","review_level":"R1_self|R2_fresh_context|R3_independent_model","findings":[{"severity":"low|medium|high","finding":"...","recommendation":"..."}],"verdict":"..."}`

审查独立性不许造假：同上下文自查是 R1，新上下文盲审是 R2，真正另一个模型才是 R3。
