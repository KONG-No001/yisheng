# 从“吃饭了吗”到一千轮对话

前八阶段按实验问题编排。早期文件没有阶段编号，这里将对话表达、事件拆分与语义关联归入第一阶段，将归纳、纠正和时间对照归入第二阶段。脚本和数据保留相对位置，共用文件不会复制成多份。

**先看结果**　点击各节的报告可查看实答，在仓库根目录运行 `python experiments/demo.py --json` 可检查第一阶段的上下文，不发送网络请求。安装基础包后可离线检查第八阶段。

**复现实验**　历史脚本可能在导入时执行或覆盖同名结果。请在副本中操作。需要真实模型的脚本使用 `python -m pip install ".[experiments]"` 及环境变量 `DEEPSEEK_API_KEY`。默认模型名为 `deepseek-v4-flash`，可以通过 `YISHENG_MODEL` 切换。编码模型优先读取本目录的 `.bge-small-zh`，未提供时按模型名称加载。真实请求、模型下载和运行时间因环境而异。已保存的结果不会因重跑而保证完全相同。

## 01　如何表达和找到经历

从“晚饭后遇见老王”出发，先观察 `recall` 工具如何逐步展开消息，再保持问题不变，对照 Mermaid、等信息纯文本和无记忆。历史追问的三个事实，前两组均为 3/3，无记忆组为 0/3。这个小样本无法证明 Mermaid 本身优于纯文本。

然后把一段模拟对话拆成五个事件。对事件摘要计算向量，画出所有两两余弦相似度，并用新问题检索原话。用户的疲惫和小林的疲惫相似度为 0.7496，这也说明语义接近不能决定主体相同。

- [逐步展开示例](demo.py) · [真实工具循环](index-backup.py) · [原始运行记录](last-run.txt) · [追问记录](last-run-followup.txt)
- [Mermaid 提示](index.py) · [对照代码](compare.py) · [两组报告](comparison-report.md) · [三组报告](comparison-three-groups-report.md)
- [事件提取](events.py) · [引用结果](events-result.md) · [五个节点的 Mermaid 网络](events-network.mmd)

## 02　如何形成认识、纠正旧事并保留时间

用多条事件生成可以回查来源的归纳，加入新证据后区分更正与状态变化。月度六组对照中，完整 30 轮上下文得到 22/24，事件加归纳和溯源得到 23/24；后者附带了错误的时间线。单独增加时间线后，时间追问从 20/24 到 24/24。不同题集的分数不宜直接相加。

- [归纳过程](distill.py) · [归纳结果](derived-E1.json) · [纠正过程](revise.py) · [纠正结果](revision-result.json)
- [一个月的回放](month-report.md) · [六组实验](six.py) · [对照报告](six-report.md)
- [时间线建立](build_timeline.py) · [时间实验](time_compare.py) · [结果](time-report.md)

## 03　按时间增量生长

每天只用此前积累的节点回答，再写入原始对话。第 30 天有 30 条事件、19 条有效归纳、17 条有效状态、1 条澄清和 113 条累计关系。原始回答在各次重放中固定，不会把预测答案当作新增事实。

[代码](grow.py) · [初次运行](growth-first.json) · [修订前](growth-before-guard.json) · [逐轮增量](growth.json) · [报告](growth-report.md)

## 04　退出窗口之后能不能再想起

复用第三阶段的写入与向量命中，对比原网络、仅窗口、完整唤醒和原话唤醒。追加的原话唤醒组将输入从 25,117 降至 17,554 Token，保留第 28 天旧车站的联想。短文本无损压缩再保留摘要反而增加了总字节。

[代码](stage4.py) · [120 条原始回复](stage4-results.json) · [归档](stage4-archive/) · [报告](stage4-report.md)

## 05　一年规模下的读取压力

模拟 365 天 1,370 个事件。后 335 天由模板生成并标注关系和状态。月末事实问题答对 110/115，错误集中在不同项目的延期原因。预留一个直接命中位置修复了五个错例，另有一次旧班次回流。这个阶段没有测量自主写入的误差累积。

[回放](stage5.py) · [年末复测](stage5_end.py) · [证据覆盖对照](stage5_check.py) · [全部结果](stage5/report.md)

## 06　一个月后重新找到当时的原文

程序记录任务进度和观察。更换文库版本、结束进程，再问原文、出处、理解和当时的答复。保存快照的两组准确还原历史原文。只查当前库时返回新版。去掉工作区后无法确定暂停任务的下一步。

[工具与查询](stage6.py) · [首次调用](stage6/lookup-O01.json) · [恢复轨迹](stage6/both.json) · [报告](stage6/report.md)

## 07　谁来决定保留什么

从空库开始，12 轮对话的记忆变更由模型提出。日常交互和空闲自由整理都没有产生沉睡操作，逐条审视后模型归档了 7 条，形成 1 条跨事件认识。三组恢复实验只有一组按旧版制卡。追加工具校验后，三组均符合原始快照。

[过程](stage7.py) · [最初快照](stage7/checkpoint.json) · [逐条审视](stage7/audit/review.json) · [报告](stage7/report.md)

## 08　让同一套引擎连续运行一年

使用第五阶段的部分用户原话，去掉标签和旧回复，从空库顺序运行 1,000 轮。写入 1,125 个节点。冻库后 44 道事实题最终 33 道正确、10 道未答出、1 道明确答错。另有 8 道开放题。工作区积压与跨人物替代是主要问题。

[年度代码](stage8.py) · [复现说明](STAGE8.md) · [输入](stage8/inputs.json) · [数据库](stage8/year.db) · [评测](stage8_eval.py) · [完整报告](stage8/report.md)

## 09　固定写入历史，改变读取方式

[脚本](stage9.py) · [报告](stage9/report.md) · [逐题结果](stage9/queries.json) · [工作区](stage9/work.json)

在仓库根目录安装实验依赖，指定本机已有的 BAAI/bge-small-zh-v1.5 模型目录。

```bash
python -m pip install -e ".[experiments]"
python experiments/stage9.py --model /path/to/bge-small-zh-v1.5
```

程序只读打开第八阶段快照并复制到临时目录，覆盖 stage9 下的三份结果。每轮先选择任务，再应用原轨迹增量。历史题统一使用年末状态。检索过程中不调用对话模型。

## 10　哪些关联可以更新旧事实

[报告](stage10/report.md) · [逐边重放](stage10/pairs.json) · [首位摘要复核](stage10/history.json)

在仓库根目录执行 `python -m pip install -e .` 后运行 `python experiments/stage10.py`。脚本读取第八阶段快照及第九阶段候选，写入 stage10 目录。逐对重放固定了旧目标，使用常量向量，不调用模型。开发样本的分类在脚本开头，可对照原话复核。

### 10 续　从空白人物表开始的一年

[年度报告](stage10/year/report.md) · [年末问答](stage10/year/questions.md) · [逐轮评分](stage10/year/audit.json) · [原始模型输出](stage10/year/trace.json)

从仓库根目录执行。只核对已归档的实验时，无需密钥，以下命令会重建评分文件。

```bash
python -m pip install -e .
python experiments/stage10_score.py
```

在线复现实验会发送模拟对话到 DeepSeek 并产生费用。配置环境变量 `DEEPSEEK_API_KEY`，可选 `YISHENG_MODEL`。下面三步分别执行 1,000 次串行身份抽取、导出并覆盖归档、66 次独立问答。建议在仓库副本中运行。

```bash
python -m pip install -e ".[experiments]"
python experiments/stage10_year.py
python experiments/stage10_score.py --export local/identity.db
python experiments/stage10_probes.py
```

首次启动时 `local/identity.db` 应不存在。中断后重复第一条 Python 脚本命令会检查已提交的输入和身份变更，从下一轮恢复。年度评分只接受原始策略生成的库。若要另行验证加强校验对后续模型输入的影响，可执行 `python experiments/stage10_year.py --checked`。这会另外调用模型，保存在 `local/identity-checked.db`。本次报告只对原始提议做离线二次校验。

### 10 续　纠正已形成的身份关联

[逐例结果](stage10/repair/report.md) · [两组只读问答](stage10/repair/probes.json) · [可撤销的分组](../yisheng/ledger.py)

安装本地包后，无需模型即可运行 `python experiments/stage10_repair_score.py`，按操作重建每轮分组并核对派生关系的增减。全部输入为新编的中文短对话。两组独立运行，每段内部严格串行，段间不共享历史。

需要重新调用 DeepSeek 时，在仓库副本中配置实验依赖与密钥，依次执行 `python experiments/stage10_repair.py`、`python experiments/stage10_repair_qa.py` 和离线评分脚本。前两步会产生费用并覆盖既有结果。报告中的案例分析针对本次归档，重跑后需重新核对文字描述。

## 11　认知的形成、撤销与再次纠正

[报告](stage11/report.md) · [64 次独立问答](stage11/answers.json) · [逐轮写入](stage11_run.py)

安装本地包后执行 `python experiments/stage11_score.py`，从归档恢复四段对话并离线评分。在线复现需实验依赖和 DEEPSEEK_API_KEY，在仓库副本里依次运行 stage11_run.py、stage11_qa.py、stage11_score.py。前两步会产生 API 费用并覆盖结果。报告中的案例分析对应本次归档，重跑后需重新核对。

`Cognition.observe(quote, propose)` 让模型根据原话和已有版本提出更新。决策为空时只追加原话。历史查询 `at(4)` 取第 4 轮结束时有效的版本，`at()` 取最后一版。旧解释不能充当原始证据。此原型只维护单主题，不自动写入主引擎。

### 11 续　命题并存与五类关系

[对照结果](stage11/network/report.md) · [逐题原始回答](stage11/network/answers.json) · [局部诊断](stage11/network/diagnostic.json)

在仓库根目录安装本地包后运行 `python experiments/stage11_graph_score.py` 可离线验证并重新评分。在线重跑需配置实验依赖和密钥，在仓库副本中依次运行 `experiments/stage11_graph.py`、`experiments/stage11_graph_qa.py`、`experiments/stage11_graph_diag.py` 和评分脚本。前三步会调用付费 API 并覆盖存档。个案解读对应当前存档，重新生成后需复核。

### 11 续　主动寻找反例与独立审查

[评分约定](stage11/logic/rubric.md) · [四组结果](stage11/logic/report.md) · [逐边复核](stage11/logic/audit.md) · [原始回答](stage11/logic/answers.json)

在仓库根目录安装本地包后执行 `python experiments/stage11_logic_score.py`，可离线复核已归档的边集及回答。A 直接生成，B 独立审查，C 主动检索反例后修订，D 对 C 再审查。四组共享当轮原始候选，按时间截取网络进行问答。

如需另跑，在仓库副本中配置实验依赖和密钥，执行 `python experiments/stage11_logic.py`。该命令会调用付费 API 并覆盖四段轨迹与回答。重新生成的节点编号、关系和含义可能改变。请依据评分约定重新判定后更新 `stage11_logic_labels.py`、评分脚本中的关键边映射及个案分析。原标签仅适用于这次存档。

### 11 续　逐条审查与上下文长度

[实验报告](stage11/single/report.md) · [逐边判断与错题](stage11/single/details.md)

执行 `python experiments/stage11_single_score.py` 可离线重建各组子图、核对证据范围和重算成绩。输入为上一组 logic 归档的 A 组节点和候选边，主实验 234 次审查和 96 次问答，附加长度诊断 78 次审查。

需要新调用时，在仓库副本里配置实验依赖和密钥，依次运行 `experiments/stage11_single.py`、`experiments/stage11_single_pad.py` 和评分脚本。前两步会调用 Flash 和 Pro 并覆盖存档，模型设置须与原实验一致。个案解读针对现存结果。审查返回不成立或证据不足时仅在对应实验图中排除关系，归档仍保留原始判断。

## 第十一阶段 · 待确认认知

[月度复审报告](stage11/month/report.md) 可以通过 python experiments/stage11_month_score.py 离线重建。逐日输入与第八阶段前 30 条逐字核对。

需要重新调用模型时，在副本中使用空的 stage11/month 目录，按顺序执行 stage11_month.py、stage11_hypotheses.py、stage11_probes.py 和 stage11_month_score.py。前两个实验按完整日续跑，第三个会覆盖诊断结果。报告末尾的人工解读只针对当前归档。

## 第十一阶段 · 原子认知与双向取证

[四轮逐日回放](stage11/atoms/report.md) 可运行 python experiments/stage11_atoms_score.py 离线复核。原始档案位于 stage11/atoms。需要重新调用时，在副本中新建空的归档目录，依次运行 python experiments/stage11_atoms.py GROUP，将 GROUP 分别替换为 trace、strict、open、local。已有结果按完整日续跑。报告中的人工复核仅针对当前存档。

## 第十一阶段 · 认知范围和修正

[逐日报告](stage11/scope/report.md) 可通过 python experiments/stage11_scope_score.py 离线重建。个案和总览对应归档版本。需重新调用时，在仓库副本使用空的 stage11/scope 目录，保留 atoms/local.json，按顺序执行下列命令。前两步可按完整日续跑，第三步覆盖追加核验。

```bash
python experiments/stage11_scope.py
python experiments/stage11_scope.py --paired
python experiments/stage11_scope_audit.py
python experiments/stage11_scope_score.py
```

## 第十一阶段 · 确定性逻辑约束

[对照报告](stage11/rules/report.md) 可用 python experiments/stage11_rules_score.py 离线重建。需要保留 scope 的 trace.json 和 audit.json，以及 rules 的 trace.json。个案分析针对归档样本。原始运行不含次数和序号检查，离线重放单列这一变体。

需要重新调用模型时，在副本中使用空的 stage11/rules 目录执行 python experiments/stage11_rules.py。新建实验默认包括数量检查，旧存档按原规则续跑。约束在模型复核后、写入前执行，未接入默认引擎。

## 第十一阶段 · 形式命题和跨日推理

运行 python experiments/stage11_formal_report.py 可离线重建[报告](stage11/logic_month/report.md)和证明链。通用规则位于 [rules.json](stage11/logic_month/rules.json)，无需修改 Python 即可增加使用已有谓词和比较运算的规则。个案分析只适用于当前存档。

如要重新调用模型，在副本中为 stage11/logic_month 只保留 rules.json，依次执行下列命令。前三步按完整日续跑，第四步重建前缀提取记录，最后一步离线执行推理。

```bash
python experiments/stage11_formal.py
python experiments/stage11_formal.py --abstract
python experiments/stage11_formal.py --typed
python experiments/stage11_formal_blind.py
python experiments/stage11_formal_report.py
```

## 第十二阶段 · 概念关联、反向推理与污染

[实验报告](stage12/report.md) 和 [四组图及规则证明](stage12/results.json) 可用 python experiments/stage12_score.py 离线重建。不需要模型密钥或本地向量权重。逐边标注与个案解读只适用于存档版本，未参与推理。新样本请重新复核。

如需重新调用模型，在仓库副本改用空的 stage12 结果目录。按顺序执行下面的脚本。向量脚本默认查找同级 memory-demo 的 .bge-small-zh 目录，也可通过 YISHENG_BGE 指定本地目录。找不到时由 sentence-transformers 加载 BAAI/bge-small-zh-v1.5，权重差异可能改变候选。

```bash
python experiments/stage12_extract.py
python experiments/stage12_vectors.py
python experiments/stage12_links.py
python experiments/stage12_graph.py
python experiments/stage12_audit.py
python experiments/stage12_score.py
```

## 第十二阶段 · 证据血缘与纠错

[污染注入报告](stage12/lineage/report.md) 可用 python experiments/stage12_lineage_score.py 离线重建。依赖上一步 D 组的 days、cosine、links 和 reverse 存档。实验使用原话日期作为来源 ID，候选内容的生成来源与后来验证来源分别记录，撤销不改动历史原话。模式比较使用共享原始判断，题目和注入样本为这次实验设计，问答只读指定认知。报告个案仅对应当前存档。

需重新调用时，在副本里使用空的 stage12/lineage 结果目录，按顺序执行以下脚本。第一步可按完整日续跑，后续步骤会覆盖同名结果。

```bash
python experiments/stage12_lineage.py
python experiments/stage12_dual.py
python experiments/stage12_isolated.py
python experiments/stage12_lineage_qa.py
python experiments/stage12_lineage_score.py
```

## 第 13 至 20 阶段

| 阶段 | 问题与结果 | 复核材料 |
|---|---|---|
| 13 | [横向对照](stage13/report.md)采用四组有效结果。Hindsight 未完成初始化，不计分。 | [原答](stage13/answers.md) |
| 14 | [完整经历与时间回查](stage14/report.md)让被更新的经历仍能随日期返回。 | [逐题对照](stage14/answers.md) |
| 15 | [年度经历回放](stage15/report.md)保留 230 条相似原话，指定经历进入前四位 122 次。 | [方法](stage15/method.md) |
| 16 | [多路检索](stage16/report.md)在给日期时命中 230/230，去掉日期后为 188/230。 | [汇总](stage16/summary.json) |
| 17 | [主体隔离](stage17/report.md)防止近音人名互相替代，旧回复仍有错名。 | [方法](stage17/method.md) |
| 18 | [十轮睡眠](stage18/report.md)出现新关联和误纠正。双复审也可能放过错误。 | [全部候选与证据](stage18/details.md) |
| 19 | [年末访谈](stage19/report.md)检查个人画像、依据、未知信息和记忆遗漏。 | [三组原答](stage19/answers.md) |
| 20 | [统一入口与版本验证](stage20/report.md)在临时库重建年度节点，复核读取和证据隔离。 | [离线审计](stage20/audit.py) |

### 按成本选择复核方式

安装基础包后，在仓库根目录执行以下命令。它们不调用在线模型。第 18、19 阶段命令会重建派生报告，请先保存手工改动。

```bash
python -m unittest discover -s tests
python -m experiments.stage20.audit
python -m experiments.stage18.audit
python -m experiments.stage19.transcript
```

年末回放读取第 17 阶段的压缩轨迹和第 8 阶段的年度输入。本地 year.db、模型权重及私有配置不随版本分发。重做在线实验时先看各阶段方法，部分脚本固定模型名、需要本地数据库或额外第三方服务。第 15 至 19 阶段如需重算向量，请设置 YISHENG_BGE 指向本地模型目录。模拟数据不能替代真实用户验证。

## 归档说明

原始模型结果和失败样本按原文件保存。发布副本对入口做了可移植性调整，包括移除硬编码凭据、切换包导入、允许读取本地模型或按名称加载，以及修复最初 memories.json 末尾多余的“询问”两字。不同阶段的原始提示、状态结构、窗口和评分规则均有变化。
