# LENS — Leadership Evidence & Navigation System

把领导的聊天记录、会议发言、决定文件变成**可验证的决策档案**：蒸馏条件化决策规律、审计逻辑漏洞、登记预测并验证命中率，给出向上协作建议。

和“解码领导一句话”“贴人格标签”类工具的区别：LENS 不做一次性猜测。它维护一个本地证据库，每条规律挂原文证据和反例，按事件簇数量升级置信度，每次重要判断登记为预测、到期验证——**准不准，用命中率说话**。

## 快速开始

要求：Python 3.10+，无第三方依赖，无联网。

```bash
# 1. 初始化证据库（数据只存本地）
python3 scripts/lens.py init --db ./lens-data/lens.sqlite3
python3 scripts/lens.py add-leader --db ./lens-data/lens.sqlite3 --leader-id L-1 --name 领导A

# 2. 导入材料（TXT/MD/JSON/JSONL/CSV，支持 GBK 编码）
#    --speakers 给已知说话人名单，避免“结论：”类冒号行被误判
python3 scripts/lens.py import --db ./lens-data/lens.sqlite3 --leader-id L-1 \
  --path ./inbox --speakers 领导A,我

# 3. 检索证据
python3 scripts/lens.py search --db ./lens-data/lens.sqlite3 --leader-id L-1 --q 预算
```

配合 AI Agent 使用：把本目录作为 Skill 安装（`SKILL.md` 是入口），Agent 负责运行 CLI、蒸馏规律、审计和落库，你只负责提供脱敏材料和看结论。也可以纯手动用 CLI 当证据库。

## 核心机制

- **证据纪律**：结论分 FACT / INFERENCE / HYPOTHESIS / RECOMMENDATION / UNKNOWN；动机与人格永远是推断。
- **规律升级阈值**：Candidate ≥1 个独立事件；Provisional ≥3 个事件簇、≥2 种情境；Verified ≥5 簇、≥3 情境、≥2 个相隔 30 天以上的时间窗、查过反例。同一决策链只算一簇。
- **六层逻辑审计**：命题概念 → 隐藏前提 → 推理结构 → 谬误 → 数据陷阱 → 管理执行层。先重建最强版本再批评。
- **预测闭环**：重要判断登记预测（到期日、可观察结果、依据），到期验证，命中率校准置信度。
- **档案闭环**：decision / rule / prediction / audit 四类记录可增删查改，带类型链接（supports/contradicts/supersedes…）和修订历史，跨领导隔离。

## 隐私与合规（请先读）

- 只导入你**合法持有**的材料；领导请匿名化（如“领导A”），不要存真实姓名和公司敏感信息。
- 数据只存本地 SQLite，不上传任何服务。不要在公司设备/网络上运行，除非公司政策允许。
- 本工具用于自我保护与专业协作，**不用于骚扰、胁迫、报复、歧视或操纵**。
- AI 分析可能出错；重要结论请回查原文证据。

## 反馈（帮助改进，但不要发原始材料）

请用 `FEEDBACK_TEMPLATE.md` 提交脱敏反馈：预测命中/落空、误判类型、导入格式问题。**不要**在 Issue 里贴真实聊天记录。

## 许可证

MIT，见 `LICENSE`。
