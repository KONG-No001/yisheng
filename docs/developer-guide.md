# 忆生开发者使用手册

## v0.2.0-alpha 统一入口

新接入推荐安装整个包。只需要基础能力时，可以继续使用后面的[单文件起步](#单文件起步)。[接口参考](engine.md)列出操作协议和独立模块。[实验目录](../experiments/README.md)保留各阶段原始口径。

```bash
python -m pip install .
python examples/integrated.py
```

[可执行示例](../examples/integrated.py)给出了离线适配器。生产接入时，`encode(list[str])` 要返回归一化、定长、行数与输入一致的 float32 二维数组。数据库重开后必须沿用相同的向量模型和维度。`generate(prompt, context)` 返回一对值，分别是解析后的 JSON 字典与 [输入 Token, 输出 Token]。可选的 `library(day)` 返回带 subject、quote、source 的文档列表，默认空库。

### 一次调用的边界

```python
from yisheng import MemoryEngine

def chat(path, encode, generate, day, user):
    with MemoryEngine(path, encode, generate) as m:
        return m.observe(day, user)  # 返回字符串，并落库一轮
```

宿主已经负责生成回答时，先调用 `m.context(day, user)` 读取材料。它不会保存这次用户输入。不要再用 observe 重复回答同一轮。本版本尚未提供将宿主已完成的对话直接写入的旁路 API。

```mermaid
flowchart TD
    Q["用户输入"] --> I["主体与日期约束"]
    I --> R["语义、关键词、关系、时间"]
    R --> H["原话、事件、任务、已验证线索"]
    H --> A["模型决定回答或调用工具"]
    A -->|find / lookup / card| H
    A -->|回答与变更| V["证据、替代与主体检查"]
    V --> DB[("SQLite")]
    DB --> S["显式 sleep 或每 20 轮反思"]
    S --> P["隔离候选"]
    P --> J{"后续原话与宿主审查"}
    J -->|支持| H
    J -->|反驳| X["撤销"]
    J -->|没有足够证据| P
```

### 方法速查与返回值

下表中的 m 为已打开的 MemoryEngine。日期采用 ISO 格式。编号依写入顺序产生，示例采用新库。

| 调用 | 返回与用途 |
|---|---|
| `m.observe("2025-01-01", "小林现在上晚班。")` | 模型的回答字符串。明确排班按主体、属性、月份绑定。 |
| `m.recall("小林上什么班", limit=1)` | 例如 ["M1"]。一般检索可能返回 E 编号。 |
| `m.context("2025-01-02", "小林上什么班")` | 字典含 today、user、history、work、next_task_id、quotes、hints。quotes 保留时间和历史标识，history 还包含可更新的事实编号。 |
| `m.find("2025-01-02", "再查一下", "小林上什么班")` | 供模型二次回查的编号列表，例如 ["M1"]。检索范围取自第三个参数。 |
| `m.timeline(["E1"])` | 以节点编号为键的原话字典。发生替代时优先保留最新状态。 |
| `m.working("2025-01-02", "继续上次任务")` | 至多四个任务的字典，无任务时为 {}。工具快照从任务 ref 找回。 |
| `m.profile("2025-12-31", "你了解我吗", limit=12)` | 返回 user、quotes 和 hints。quotes 为轮号到 [日期, 原话] 的映射，按命中与时间分散取样。排班和明确月份请用 context。 |
| `m.sleep(turns=[1, 2])` | 例如 ["S1"]。返回本次新候选编号，未产生新项时为 []。 |
| `m.claims()` | 以 M 或 S 编号为键，值含 kind、text、refs、state。此处 refs 是用户轮号，区别于节点的 M 编号。 |
| `m.review("S1", 3, "检查了相机", "支持")` | 返回事件字典，result 可为“独立原话支持”“同源或非后续证据”“未取得有效证据”等。 |
| `m.analyze()` | 返回身份账本、认知图、逻辑引擎三元组，默认不推断。 |

### 睡眠和撤销

每 20 轮的 reflect 仍按现有窗口请求归档和归纳。另可在空闲时显式调用 sleep。默认取最近 32 轮，指定 turns 可重新组合更早的原话。每次仅处理一批，宿主安排调用频率。设定 limit 可改变批量上限。请求仍会发送到配置的模型服务。

模型读到 quotes 与 prior 时，可返回 `{"link":[["两次拍鸟都检查过设备",1,2]],"idea":[]}`。两个轮号需来自本批不同日期的不同原话。模型旧回复和睡眠结论不能作为原话编号参与证明。文本去重不保证语义去重。

```python
# 对应 integrated.py 的三轮拍鸟示例
ids = m.sleep(turns=[1, 2])       # 在第三轮开始前执行
print(m.claims())                 # S1 的 state 为隔离
m.observe("2025-02-01", "今天出门拍鸟前又检查了相机。")
if ids:
    m.review(ids[0], 3, "拍鸟前又检查了相机", "支持")
    print(m.context("2025-02-02", "拍鸟前做什么")["hints"])
```

review 的“支持”或“反驳”由宿主判定。引擎检查引用原文、时序和同源关系，无法保证语义判断正确。支持需要晚于候选创建轮次的新原话。后续反例可传入“反驳”撤销。任一来源轮发生事实替代时会保守撤销关联认知，即使同轮还有其他事实。历史不会物理删除。未验证候选不会作为回复线索返回。

### 分析与逻辑

analyze 按轮回放原话，回调负责提出结构化数据。结果只在内存中，宿主决定是否进一步核验。以下例子展示根据明确地点陈述推导一条关系。

```python
def atoms(n, day, text):
    if text == "小林在北湖":
        yield ("地点", "小林", "北湖"), text

rules = [{"name": "有人", "if": [("地点", "?人", "?地")],
          "then": ("有人", "?地")}]
people, graph, logic = m.analyze(atoms=atoms, rules=rules)
print(logic.proof.get(("有人", "北湖")))  # 命中时含 rule 与 from
```

identity(n, user, view) 提供 fact、people、pending 的完整身份划分。cognition(n, user, view) 提供 nodes 与 edges，支持限定、补充、支持、反驳和撤销。两种回调与 atoms 可单独使用。[组合测试](../tests/test_integrated.py)展示输入输出。形式规则由宿主提供，原子必须附当轮原话片段。推论不会自动回写事实库。

### 旧库与部署

关闭原进程，先用 SQLite 备份复制旧库，在副本试用。首次打开会增加 reflection 表，旧记录不会自动补齐 E 节点、排班属性或工具来源。旧版读取器不会执行新隔离策略。按用户分库并保持单写入者，每次提交后按需重建索引。day 提供查询参考日期，不能用于权限隔离或历史快照。不要在向量模型变更后直接复用旧向量。模型调用或写入失败后关闭并重开。示例只写模拟数据，真实接入需在发送前过滤敏感字段。

## 基础版 Engine

以下保留原单文件接入和逐方法示例。统一版复用这里的工具协议，查询方式及认知可见性以本页前半部分为准。


把 [engine.py](../yisheng/engine.py) 放在自己的 Agent 旁边，就能用 SQLite 跨会话保存记忆。先用下面的离线例子验证写入和重启，再把两个演示函数换成自己的向量模型和对话模型。

[单文件起步](#单文件起步) · [接入自己的-agent](#接入自己的-agent) · [方法速查](#方法速查) · [记忆生命周期](#记忆生命周期) · [一轮对话的运行流程](#一轮对话的运行流程) · [排错](#排错)

## 单文件起步

使用 Python 3.10 或更新版本。在空目录里放两份文件，`engine.py` 从仓库的 `yisheng/` 目录复制，`agent.py` 使用下方代码。首次运行会在脚本旁边创建 `mint.db`。用一份新的演示库，避免混用真实数据和演示向量。

```bash
python -m pip install "numpy>=1.24,<3"
```

```python
# agent.py
from pathlib import Path

import numpy as np

from engine import Engine

DB = Path(__file__).with_name("mint.db")


def encode(texts):
    # 用两个方向区分薄荷与其他主题，方便离线验证。
    return np.array([[1, 0] if "薄荷" in t else [0, 1] for t in texts],
                    dtype=np.float32).reshape(-1, 2)


def generate(policy, ctx):
    if "nodes" in ctx:  # 第 20 轮等整理请求
        return {}, [0, 0]
    user = ctx["user"]
    history = ctx["history"]
    if user.endswith("？"):
        fact = next((m["text"] for m in history.values() if "薄荷" in m["text"]), None)
        return {"a": fact or "还不知道。"}, [0, 0]
    if "搬到" in user:
        old = next(k for k, m in history.items() if "薄荷" in m["text"])
        return {"a": "位置已更新。", "replace": [[old, user, user]]}, [0, 0]
    return {"a": "记下了。", "m": [[user, user]]}, [0, 0]


def library(day):
    return []


if __name__ == "__main__":
    with Engine(DB, encode, generate, library) as memory:
        if memory.n == 0:
            print(memory.observe("2025-01-01", "薄荷放在厨房窗台。"))
            print(memory.observe("2025-01-02", "薄荷搬到南阳台了。"))

    # 新建实例，只从数据库恢复，不传前两轮聊天记录。
    with Engine(DB, encode, generate, library) as memory:
        print(memory.recall("薄荷的位置"))
        print(memory.observe("2025-02-01", "薄荷在哪里？"))
```

运行 `python agent.py`。第一次应看到四行，再跑一次只显示最后两行。

```text
记下了。
位置已更新。
['M2']
薄荷搬到南阳台了。
```

问句里没有“南阳台”。答案来自 `ctx["history"]` 中检索出的 M2。演示函数只处理这组句子，适合检查数据链路。换真实编码器时请新建数据库，已有向量不会自动重算。

## 接入自己的 Agent

先决定由谁生成最终回复。

| 你的 Agent 需要什么 | 调用方式 | 谁负责写入 |
|---|---|---|
| 模型同时回复并决定记住什么 | 把已有模型包装成 `generate`，每轮调用一次 `observe` | 引擎校验并提交 |
| 已有自己的规划、工具循环和回复逻辑，只缺历史 | 调用 `context` 取上下文，或用 `recall` 取 ID | 这两次读取均不写入。要保存新轮次，可让 `observe` 调用你的适配器并返回已有回复和记忆操作 |

### 把模型接到三个回调

如果已有编码器和聊天客户端，下面的工厂函数可以代替演示里的三个回调。约定 `encoder` 提供 SentenceTransformer 风格的 `encode`，`client` 提供 OpenAI 兼容的 Chat Completions 接口并支持 JSON 输出。客户端密钥由宿主配置。完整的 DeepSeek 版本见 [chat.py](../examples/chat.py)，单文件使用时把其中的导入改为 `from engine import Engine`。

```python
import json
import numpy as np
from engine import Engine


def open_memory(path, encoder, client, model, persona="回答简洁自然。"):
    def encode(texts):
        vectors = encoder.encode(texts, normalize_embeddings=True)
        return np.asarray(vectors, dtype=np.float32)

    def generate(policy, context):
        result = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": persona + "\n" + policy},
                {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
            ],
            response_format={"type": "json_object"},
        )
        decision = json.loads(result.choices[0].message.content)
        usage = result.usage
        return decision, [usage.prompt_tokens, usage.completion_tokens] if usage else [0, 0]

    return Engine(path, encode, generate, lambda day: [])


# 在宿主中传入已经初始化的对象，每个用户使用独立路径。
# with open_memory("user42.db", encoder, client, model) as memory:
#     reply = memory.observe("2025-03-01", "我的薄荷搬到书房了。")
#     print(reply)
```

保留每次传入的 `policy`。普通轮次需要回复，整理轮次会切换提示和输入结构。一次 `observe` 可能多次调用模型，宿主只向用户展示它最终返回的字符串。

| 回调 | 输入示例 | 返回示例与约束 |
|---|---|---|
| `encode(texts)` | `["薄荷", "北湖"]` | 演示返回 `np.array([[1, 0], [0, 1]], dtype=np.float32)`。每行对应一条输入，长度归一化，形状为 `(条数, 维度)`。同库固定模型和维度 |
| `generate(policy, context)` | 系统提示字符串和下文的 `context` 字典 | `({"a": "记下了。", "m": [["薄荷在南阳台", "南阳台"]]}, [120, 23])`。返回解析后的字典和输入、输出 Token 数 |
| `library(day)` | `"2025-02-01"` | `[{"subject":"园艺","quote":"薄荷喜湿。","source":{"title":"种植笔记","page":3}}]`。只提供该用户可读的资料，无资料返回 `[]` |

### 保留宿主的工具循环

例如宿主已经拿到最终回复和结构化记忆操作，可以用一个适配器交还这次结果。下面的 `decide` 代表你的 Agent，它接收上下文，执行自己的工具循环，最终返回回复字符串和操作字典。它不应在内部再次调用同一实例的 `observe`。

```python
def wrap_agent(decide, review):
    def generate(policy, ctx):
        if "nodes" in ctx:
            return review(policy, ctx)  # 例如 ({}, [0, 0])
        reply, ops, usage = decide(ctx["user"], ctx["history"], ctx["work"])
        return {**ops, "a": reply}, usage
    return generate
```

例如 `decide` 返回 `("记下了。", {"m": [["薄荷在书房", "搬到书房"]]}, [80, 16])`。把 `wrap_agent(decide, review)` 作为构造函数的第三个参数。由宿主处理完的工具操作不要再返回 `tool` 字段。外部工具结果不会自动获得观察 ID，只有内置 `lookup` 能在本轮生成可绑定的观察快照。

## 方法速查

以下覆盖基础版 `Engine` 的全部方法。示例沿用 `agent.py` 的函数。日期按时间顺序传入，格式为 `YYYY-MM-DD`。历史库里的 `day` 用于计算近期窗口，传一个更早的日期不会把数据库回滚到当天。

### 创建和关闭

```python
from agent import DB, encode, generate, library
from engine import Engine

with Engine(DB, encode, generate, library) as memory:
    print(memory.n)  # 首次完整运行 agent.py 后为 3，后续每问一次加 1

scratch = Engine(":memory:", encode, generate, library)
print(scratch.close())  # None
```

| 方法 | 输入 | 输出和副作用 |
|---|---|---|
| `__init__` | `Engine("mint.db", encode, generate, library)` | 构造表达式得到实例，初始化方法自身返回 `None`。自动建表并加载节点、向量和任务。父目录需要预先创建 |
| `__enter__` | `with memory as current: ...` | `current is memory` 为 `True` |
| `__exit__` | 正常离开时由 Python 传入 `(None, None, None)`，异常时传入异常类型、值、回溯 | 关闭连接并返回 `None`，异常继续传播 |
| `close()` | `scratch.close()` | 返回 `None`。文件库可重开，`:memory:` 库在关闭后消失 |

### 一轮写入和四种读取

在 `agent.py` 旁新建 `inspect_memory.py`，先跑过一次 `agent.py`，再运行下面的代码。

```python
from agent import DB, encode, generate, library
from engine import Engine

day = "2025-02-01"
q = "薄荷在哪里？"
with Engine(DB, encode, generate, library) as memory:
    print(memory.recall("薄荷的位置", limit=1))  # ['M2']
    print(memory.find(day, q, "薄荷"))           # ['M2']
    print(memory.working(day, q))               # {}
    print(memory.context(day, q))               # 见下方
    print(memory.observe(day, q))               # 薄荷搬到南阳台了。
```

`context(day, q)` 在这个例子里返回的 Python 字典如下，按 JSON 排版。

```json
{
  "today": "2025-02-01",
  "history": {
    "M2": {
      "day": "2025-01-02",
      "n": 2,
      "text": "薄荷搬到南阳台了。",
      "status": "active",
      "evidence": "薄荷搬到南阳台了。",
      "prev": "M1"
    }
  },
  "work": {},
  "user": "薄荷在哪里？"
}
```

| 方法 | 返回值与选取规则 |
|---|---|
| `recall(q, limit=4)` | 返回按相似度排序的 ID 列表。归档节点可参与；命中旧节点时沿 `next` 找到新版，排除失效项并去重。空库或 `limit < 1` 返回 `[]`。没有最低相似度门槛 |
| `find(day, user, arg)` | 模型追问时使用，基础版等同 `recall(arg, 6)`。前两个参数预留给扩展，查询词取第三个参数 |
| `working(day, q)` | 返回以 T 编号为键的任务字典。基础版取全部未完成项和按字典顺序最后一个已完成项，不按日期或问题过滤。请将结果当作只读数据 |
| `context(day, q)` | 取最多四个语义命中，合并日期差不超过七天的最后三个活跃节点，再补归纳来源，`history` 最多十项。`work` 单独计算 |
| `observe(day, user)` | 返回最终 `a` 字符串。成功时写入一轮轨迹以及有效的记忆、任务变更。即使只有回复也会增加轮数 |

### 两个内部方法与序列化函数

`reflect` 提议如何整理，`consolidate` 把提议应用到当前实例。下面只在临时内存库里调用它们。**直接调用 `consolidate` 会改变内存中的节点和向量，但不会增加轮数或写入 SQLite。** 也不要指望下一次 `observe` 补写这批变更。

```python
from agent import encode, generate, library
from engine import Engine, js

with Engine(":memory:", encode, generate, library) as memory:
    delta = memory.consolidate(
        decision={"m": [["位置在厨房", "厨房"]]},
        day="2025-01-01", user="薄荷在厨房",
        visible=set(), observed={}, cards={},
    )
    print(delta)
    print(memory.reflect("2025-01-01", delta["nodes"]))  # ({}, [0, 0])
    print(memory.n)  # 0
    print(js({"位置": "厨房"}))  # {"位置":"厨房"}
```

`consolidate` 的输出如下。`visible` 是本轮可引用的记忆 ID 集合，`observed` 按观察 ID 存放本轮工具结果，`cards` 以任务 ID 为键存放成功制卡记录。

```json
{
  "nodes": {
    "M1": {"day":"2025-01-01","n":1,"text":"位置在厨房","status":"active","evidence":"厨房"}
  },
  "data": {},
  "errors": []
}
```

- `reflect(day, rows)` 把 `{"day": day, "nodes": rows}` 交给 `generate`，原样返回决策与用量。实际模型可能返回 `({"sleep": ["M1"]}, [90, 9])`。仅调用它不会修改节点。
- `js(x)` 是模块函数，输入可序列化对象，返回保留中文的紧凑 JSON 字符串。它也用于保存操作轨迹。

## 记忆生命周期

```mermaid
stateDiagram-v2
    state "活跃 active" as Active
    state "归档 cold" as Cold
    state "已被替代 superseded" as Old
    state "归纳失效 invalid" as Invalid

    [*] --> Active : 新事件、新版本或归纳
    Active --> Cold : sleep
    Cold --> Active : wake
    Active --> Old : replace 原始事件
    Cold --> Old : replace 原始事件
    Active --> Invalid : 归纳的来源被替代
    Cold --> Invalid : 归纳的来源被替代
```

每个状态表示**同一个节点**。薄荷搬家时，M1 变成 `superseded`，另建活跃的 M2。`M1.next` 指向 M2，`M2.prev` 指回 M1。归档保留向量，检索命中不会自动执行 `wake`。只有当模型提出唤醒且校验通过时，节点才重新活跃。

### 模型如何表达写入意图

每轮最终决策必须含非空 `a`，按需加入下列字段。各行是独立示例，引用 ID 以该轮可见的真实节点为准。

| 操作 | 决策片段 | 校验或效果 |
|---|---|---|
| 记录 | `{"m":[["薄荷在厨房","厨房"]]}` | 证据是本轮用户原话的连续片段或本轮观察 ID |
| 修正 | `{"replace":[["M1","薄荷在南阳台","南阳台"]]}` | 目标必须可见且为有效原始事件。直接依赖旧事件的归纳失效 |
| 归纳 | `{"idea":[["最近两次浇水都在早晨","M3","M5"]]}` | 至少来自两个不同轮次的可见活跃或归档事件。归纳不能互相充当来源 |
| 归档 | `{"sleep":["M3"]}` | 可见的活跃节点转为冷档 |
| 唤醒 | `{"wake":["M3"]}` | 可见的冷档节点转为活跃 |
| 工作任务 | `{"task":[["T1","制作摘录卡","已查到","回来后制卡","paused","O1_0"]]}` | 依次是编号、目标、进度、下一步、状态、观察 ID。状态可取 `active`、`paused`、`done`，无观察可填空串 |

引擎按表中顺序处理操作，`visible` 来自初始历史和本轮 `find` 补充的节点。写入校验能检查证据片段和引用，无法保证摘要含义正确。决定 `replace` 前，宿主或模型仍需核对人物和属性。

## 一轮对话的运行流程

```mermaid
sequenceDiagram
    participant A as 宿主 Agent
    participant E as Engine
    participant G as generate 回调
    participant D as SQLite
    A->>E: observe(day, user)
    E->>E: context 组装历史和任务
    loop 最多五次，收到最终决策即结束
        E->>G: policy 和当前上下文
        G-->>E: 决策和用量
        alt 请求工具
            E->>E: 执行 find、lookup 或 card
            E->>E: 把结果加入 tools
        else 最终决策
            E->>E: 检查回复字段 a
        end
    end
    E->>E: consolidate 校验并应用变更
    opt 每满二十轮
        E->>G: reflect 提交活跃节点
        G-->>E: 归档和归纳建议
        E->>E: consolidate 校验整理结果
    end
    E->>D: 事务提交轨迹、节点和任务
    D-->>E: 提交成功
    E-->>A: 返回回复字符串
```

主循环最多调用五次 `generate`，包含给出最终回复的那次。若最终缺少非空 `a`，引擎会抛出 `ValueError("no final answer")`。每二十轮的整理另算一次模型调用，取活跃节点中最前八项与最后十六项，去重后交给模型。

### 跟踪一次工具调用

假设首轮要求“查一下种植笔记，先别制卡”。`library` 返回上文园艺资料。下表给出三种工具和它们的返回位置。

| 模型请求 | 再次调用模型时的 `ctx["tools"][-1]` |
|---|---|
| `{"tool":"lookup","arg":"薄荷"}` | `["lookup","薄荷",观察字典]`。取最相似的一份资料，首轮首次调用的观察 ID 为 `O1_0` |
| `{"tool":"find","arg":"薄荷位置"}` | `["find","薄荷位置",节点字典]`。键为 M 编号，空库返回空字典 |
| `{"tool":"card","arg":"T1"}` | 成功时为 `["card","T1",{"saved":true,"card":卡片字典}]`。失败时第三项包含 `error` |

首轮模型读到观察后可返回 `{"a":"查到了，等你回来再做。","task":[["T1","制作摘录卡","已查到","回来后制卡","paused","O1_0"]]}`。这样引擎会保存任务及绑定的观察。单独查过资料而没有让事件或任务引用观察时，结果只留在该轮轨迹中。

下次打开同一库，模型可以请求 `card`，引擎从 T1 已绑定的快照复制原文和出处。工具成功后，模型还需返回 `{"a":"已制卡。","task":[["T1","制作摘录卡","已保存","","done","O1_0"]]}`。提交后 `memory.data["CT1"]["front"]` 是“薄荷喜湿。”，`back` 是当时的出处。基础版不会自动把任务标为完成。

## 排错

模型说“记住了”时，先核对这轮实际接受了哪些操作。以下代码只读最近一轮，适用于已经运行过的演示库。

```python
import json
import zlib
from agent import DB, encode, generate, library
from engine import Engine

with Engine(DB, encode, generate, library) as memory:
    row = memory.db.execute("SELECT trace FROM runs ORDER BY n DESC LIMIT 1").fetchone()
    if row:
        trace = json.loads(zlib.decompress(row[0]))
        print(trace["delta"]["errors"])       # [] 表示主决策没有被拒绝的操作
        print(list(trace["delta"]["nodes"]))  # 纯问答轮通常为 []
```

| 现象 | 先检查什么 |
|---|---|
| 有回复，找不到新记忆 | 看 `trace["calls"][-1]["output"]` 是否提出写入。`evidence` 错误表示证据未匹配，`target` 表示替代目标不可用。整理错误另见 `trace["review"]["delta"]["errors"]`，仅整理轮存在 |
| 实例重开后库为空 | 确认两次连接的绝对路径相同，未使用 `:memory:`，并且实际调用了 `observe` |
| 旧问题总是得到新状态 | 基础版沿更新链返回新版。通过 `memory.nodes["M2"]["prev"]` 找到旧编号，再读 `memory.nodes["M1"]`。按月份检索见[可选扩展](engine.md#可选的-windowedengine) |
| 任务无法结束 | 绑定观察的任务需要制卡回执，缺少时会记录 `no receipt`。不要用这种任务表示任意外部工具的完成状态 |
| 写入或模型调用异常 | 关闭实例后从同一文件重开，核对最近提交的轮次后再决定是否重试。避免重复执行有外部副作用的工具 |

**部署边界**　每个库只用一个写入者。不同用户分库，宿主负责校验权限。`runs` 包含原话、回复和压缩轨迹，归档不会清除这些数据，压缩也不提供保密性。避免把完整轨迹写进公共日志。基础版会加载全库节点和向量，且把全部未完成任务注入上下文，长期运行时应监测内存占用和提示长度。
