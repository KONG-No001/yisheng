# 接入忆生

v0.2.0-alpha 推荐使用完整包的 MemoryEngine。本页保留基础版协议及独立研究模块。统一版接入、单文件接入、逐个方法的输入输出和 Mermaid 流程图见[《忆生开发者使用手册》](developer-guide.md)。

`yisheng.Engine` 接收四个参数。完整用法见[离线例子](../examples/hello_world.py)和[在线例子](../examples/chat.py)。

```python
from yisheng import Engine

with Engine("my.db", encode, generate, library) as memory:
    reply = memory.observe("2025-01-01", "薄荷放在厨房窗台。")
    ids = memory.recall("薄荷的位置", limit=3)
    context = memory.context("2025-02-01", "薄荷还在吗？")
```

| 参数 | 约定 |
|---|---|
| path | SQLite 文件路径或 `:memory:`。同一个库使用同一编码模型和维度。|
| encode | 接受字符串列表，返回逐行归一化的二维 NumPy float32 数组。向量用点积比较。|
| generate | 接受系统提示和上下文字典，返回二元组 `(decision, [input_tokens, output_tokens])`。|
| library | 接受 ISO 日期，返回含 `subject`、`quote`、`source` 的资料列表。没有资料时返回空列表。|

`observe` 处理一轮对话并返回回复；`recall` 返回候选节点编号；`context` 组装下一轮输入。日期由调用方按时间顺序传入。每个数据库只用一个写入者。如果写入异常，关闭并重开实例，避免继续使用未提交的内存更改。

## 模型操作协议

以下是模型可能返回的一轮决定。没有变化的字段可省略。用户原话片段会做精确子串检查。

```json
{
  "a": "好，我记住新位置了。",
  "replace": [["M1", "薄荷搬到南阳台", "薄荷搬到南阳台"]]
}
```

| 操作 | 每项的格式 |
|---|---|
| m | [摘要, 原话片段或观察 ID] |
| replace | [被替代的 ID, 新摘要, 证据] |
| idea | [有条件的认识, 来源 ID, 另一轮的来源 ID, …] |
| sleep / wake | 待归档或唤醒的 ID 列表 |
| task | [任务 ID, 目标, 进度, 待办, active / paused / done, 观察 ID 或空串] |

模型也可先请求 `{"tool":"find","arg":"查询内容"}`、`lookup` 或 `card`。宿主依次检索记忆、检索文库或按任务 ID 制卡，再把结果交还模型。制卡只复制已有任务引用的观察快照，不执行任意程序。引擎内置提示与 JSON 处理细节见 [engine.py](../yisheng/engine.py)。

## 检索和写入

每轮优先取四个向量命中项，加入最近七天最多三个活跃节点，再沿归纳补来源，最多十条。冷档仍参与语义搜索。任务表单独注入所有未关闭任务和最近一项完成任务。每二十轮触发一次整理，模型可提议归纳和沉睡。

SQLite 的 runs 保存原话、回复与 zlib 压缩的操作轨迹，nodes 保存记忆节点和向量，data 保存任务、观察及制卡记录。常规检索不扫描 runs。节点引用可追溯到原话，但通过结构校验不保证内容真实。模型可能合并不同人物，且当前检索会沿替代边转向新状态。升级时请为历史问法和当前问法分别设计回归测试。

## 可选的 WindowedEngine

构造参数与 Engine 相同，复用相同维度、归一化方式和模型的向量。已有库试验前建议复制副本，observe 会写入数据库。

- 工作区最多展示四项，优先显式任务编号、恢复请求关联的未完成任务和近期活动任务。语义补充使用余弦阈值 0.55。制卡回执与任务观察一致时，读取为已完成，保留底层原记录。next_task_id 提示模型可用的新编号。
- 普通查询取摘要、原话两者中较高的相似度，并沿更新链读取最新状态。明确月份按记录月检索，优先用原话计算相似度，保留旧状态。裸月份取最近一次该月。find 可继承用户指定的月份。首次发言从 runs 第一轮直接读取。
- 日期过滤不推断生效区间。错误的主体关联仍会影响最新状态。窗口仅限制送给模型的任务数，仍需扫描本地候选，额外向量缓存随内容增长。

## 主体识别实验

`SubjectEngine` 继承第九阶段的检索和任务窗口，使用完整包。基础版单文件依旧可独立运行。

```python
from yisheng import ChineseSubjects, SubjectEngine

identify = ChineseSubjects(["小林", "小琳"])
with SubjectEngine("trial.db", encode, generate, library, identify=identify) as memory:
    print(memory.observe("2026-01-01", "小林上早班。"))
    print(memory.observe("2026-01-02", "小琳上晚班。"))
    print(memory.context("2026-01-03", "谁上晚班？")["history"])
```

- `identify(text)` 返回可比较的二元组，例如 `("小林", "排班")`，无法判断时返回 `None`。可以注入自己的稳定实体 ID 解析器。示例规则只覆盖部分中文句型，姓名由宿主提供，默认没有名单。
- 用户事件更新要求旧证据、新证据和本轮话语的主体与属性一致。冲突时保留独立原话，摘要归属不一致时回退到证据。工具观察独立记录。归纳还要求各来源与结论都有相同的可识别键。检查记录在 `trace["delta"]["subject_checks"]`。
- 初始历史和 find 工具结果使用同一显示规则。可识别事件附带 subject 和 attribute，归属冲突时显示证据并标记 summary_conflict。未识别时显示原话并标注 subject 为空。关联仍可跨人出现。旧库中的错误替代链仍可能跳过正确事件。
- 保守模式会漏掉一些正常纠正和跨属性归纳。无法判定时可能保留整句用户输入，包含多个事实。当前规则无法可靠消解代词、同名者、否定和复杂转述，也不验证同一主体的具体数值。请使用独立实验库。

### 无预设姓名的人物索引

[年度身份实验](../experiments/stage10/year/report.md)将人物发现和记忆替代分开。下例给出一条已解析的模型输出，接入时由模型逐轮生成 `proposal`，称呼列表从空字典开始。真实提示见 [stage10_year.py](../experiments/stage10_year.py)。

```python
from yisheng import ChineseSubjects
from yisheng.identity import CheckedIdentityBook

people = CheckedIdentityBook()
text = "阿禾来访，给薄荷换了盆。"
proposal = {"阿禾": [0, "访客", ""]}  # 0 表示模型提议新人物
events = people.apply(1, text, proposal)
print(people.names)  # {1: '阿禾'}
identify = ChineseSubjects(people.names.values())
print(identify("阿禾上早班"))  # ('阿禾', '排班')
```

每轮把 `people.names` 交给模型。即使没有具名人物也应调用 `apply(n, text, {})`。返回事件中的 `previous` 是同称呼上一次提及的轮号，`previous_shift` 是同人上一条确认班次的轮号。称呼精确匹配优先于模型提议编号。临时编号只在本次运行内有效。按用户隔离索引，重启时用原始提议按序恢复。给 `SubjectEngine` 使用时，每轮更新 `memory.identify = ChineseSubjects(people.names.values())`。此实验组件不自动并入默认引擎，不能凭同名确认现实身份。

### 纠正已写入的归属

`from yisheng.ledger import IdentityLedger` 提供短对话实验用的内存对象。创建实例后，每轮传入 `ledger.apply(text, decision)`。决策包含当前原话的连续片段 fact、完整人物分组 people 和待确认事实编号 pending。纯澄清用空字符串作为 fact。事实 ID 就是原始轮号。

举例，两个事实本来归在同一人名下。澄清轮传入 `{"fact":"","people":[["同事",[1]],["邻居",[2]]],"pending":[]}`，返回 `{"revoked":[(1,2)],"joined":[]}`。调用方可据此撤销依赖这一关系的推断。用 `view()` 读取当前分组，`relations()` 查看被归到同一人的事实对。

每个事实只能归属一人或待定，不能单独表达共同事件。标签由模型重写，并非持久人物 ID。实验保存逐轮快照，未接管主库的替代链或归纳。详见[完整实验](../experiments/stage10/repair/report.md)。

### 认知网络实验

`CognitiveGraph` 将原话轮号和认知编号分开。下面的提议是最小格式示例，实验中由模型生成。

```python
from yisheng.cognition_graph import CognitiveGraph

g = CognitiveGraph()
g.append("我想吐槽。", {"nodes": [["C1", "用户此刻希望倾诉", "想吐槽"]]})
g.append("说想吐槽时，听着就好。", {
    "nodes": [["C2", "明确表示吐槽时希望被倾听", "听着就好"]],
    "edges": [["C2", "限定", "C1"]],
})
print(g.linked("C1")["限定"][0]["evidence"])  # 听着就好
print(g.at(1)["edges"])  # []
```

边从本轮新命题指向旧命题。支持、反驳、补充和限定可通过 linked 按类查看，撤销通过 withdrawn 记录首次失效轮次。反驳保留争议，撤销后重新成立需要新的命题。at 返回当轮结束时已知的图，含历史失效节点。compact 可用 letters=True 区分节点编号和轮号。实验为内存对象，未接入默认写入流程。

## 数据边界

请使用独立的实验数据库。不会自动迁移向量模型、自动脱敏或清除过时副本。工具结果和用户内容可能含有指令，接入额外工具时应在宿主端验证权限和参数，不能把模型生成的任务当成授权。
