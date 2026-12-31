# 忆生 · Yisheng

**v0.2.0-alpha** · Python ≥ 3.10 · SQLite · NumPy

忆生为长期对话 Agent 保存经历、工具快照和未完成任务。它能沿着证据找回原话，区分旧状态与当前状态，把跨轮归纳留给后续证据核验。对话模型和向量编码器由调用方提供。

[开发者手册](docs/developer-guide.md) · [完整实验目录](experiments/README.md) · [年度访谈实答](experiments/stage19/answers.md) · [版本说明](CHANGELOG.md)

## 设计愿景 · Beyond Memory

> 记忆你我，最终在无序与有序之间，描绘出你我的模样。

同一句“今天工作挺累的”，有时意味着想安静一会儿，有时却是在开口请人帮忙。忆生希望记住这两种经历，也给下一次不同的回答留出空间。

![忆生的理想模型，从下往上依次为已实现的经历与记忆、实验中的认知、未来探索的性格与情绪，以及长期愿景中的灵魂。](docs/diagrams/vision.svg)

**当前版本**能保存对话原文与工具快照，关联、检索和唤醒记忆。从多次经历中归纳出对一个人的理解，仍处于实验阶段。新的证据可以修正或推翻原来的判断。

**未来探索**关注性格与情绪如何相互影响。同一段往事，昨天已经释怀，今天想起却可能再次难过。我们用「灵魂」来表达一个尚未回答的问题——当记忆、理解和感受不断改变，什么让时间中的“我”依然是我？

[下载设计愿景图的 Draw.io 源文件](docs/diagrams/vision.drawio)

## 整体架构

![忆生整体架构。混合检索与工作记忆共同构成模型上下文，经过校验的变更写入 SQLite。](docs/diagrams/architecture.svg)

[编辑整体架构图的 Draw.io 源文件](docs/diagrams/architecture.drawio)

## 快速体验统一引擎

在仓库根目录运行。安装后两个示例都可离线执行。

```bash
python -m pip install .
python examples/integrated.py
python examples/hello_world.py
```

[统一示例](examples/integrated.py)用固定的模型返回演示 SQLite 写入、睡眠整理、关闭重启和后续原话核验。前两次拍鸟前的准备形成候选 S1。第三次用户再次提到检查相机，示例显式提交支持判断，S1 才进入回复线索。演示使用字频向量，不衡量真实语义效果。

| 使用场景 | 入口 | 需要的文件 |
|---|---|---|
| 新 Agent，想使用组合能力 | `from yisheng import MemoryEngine` | 安装整个包 |
| 基础事件、任务与工具 | `from yisheng import Engine` | 安装包或单独复制 engine.py |
| 复现旧实验 | `WindowedEngine`、`SubjectEngine` | 安装整个包，另备实验档案 |

```python
from yisheng import MemoryEngine

# encode 和 generate 的完整定义见 examples/integrated.py
with MemoryEngine("agent.db", encode, generate) as memory:
    answer = memory.observe("2025-01-01", "我给相机充了电。")
    packet = memory.context("2025-01-02", "出门前做了什么？")
    print(packet["quotes"], packet["hints"])
```

`observe` 会请求模型回答并维护记忆。只想读取上下文时使用 `context`。请为不同用户和不同编码器使用不同数据库。模型调用可能把历史内容发给服务商。默认 SQLite 明文保存，转冷不会删除原文。

## 目前能做到什么

- 经历、状态替代、四路检索与工作记忆在同一轮调用中配合。人名约束对明确中文排班较强，跨人物、代词和复杂否定仍可能出错。
- 睡眠整理可跨日提出联系和归纳。后续原话经过核验才会激活线索。支持关系的语义判断由宿主负责。身份合并、认知网络和形式逻辑通过只读分析接口按需启用。
- [年末访谈](experiments/stage19/report.md)中，记忆组记对了排班，也漏掉了小林想去深圳的原话。睡后单题只引用了前 55 轮。为此新增跨时间取样的 `profile`，尚未验证它能提升画像质量。
- [第十八阶段](experiments/stage18/report.md)发现模型会把旧回复的错误归到正确摘要上。统一引擎没有放开睡眠自动改写事实。历史报告对应各自版本与模拟数据，不能作为本版在真实用户上的准确率。


## Hello World

需要 Python 3.10 或更新版本。推荐在新虚拟环境中打开仓库根目录，运行以下命令。

```bash
python -m pip install .
python examples/hello_world.py
```

安装只需要 NumPy 和构建工具。运行这个示例不需要 API Key、网络或模型权重。

```text
你 薄荷放在厨房窗台。
忆生 记下了。
你 周末要去北湖拍鸟。
忆生 记下了。
你 薄荷搬到南阳台了。
忆生 位置已更新。
—— 关闭数据库，一个月后重新打开 ——
你 薄荷现在放在哪儿？
忆生 薄荷搬到南阳台了。
记忆链 M1 → M3
```

[示例代码](examples/hello_world.py)用字频向量和几条固定规则代替在线模型，真实执行写入、替代、关闭、重新打开和检索。一个月是模拟日期，临时数据库在示例退出时清理。要保存自己的记录，可使用下面的在线示例。

## 记忆生命周期

![薄荷从厨房窗台搬到南阳台。旧事实留作历史回查，依赖旧事实的归纳失效。活跃记忆可以转冷和唤醒。](docs/diagrams/lifecycle.svg)

把记忆转冷后，仍然可以检索到它。更新事实则会改变当前答案。例如薄荷搬到南阳台后，问“现在放在哪儿”会查到新位置，问“以前放在哪儿”则需要沿替代关系回查旧经历。

[编辑记忆生命周期图的 Draw.io 源文件](docs/diagrams/lifecycle.drawio)

## 睡眠整理机制

![睡眠整理以历史原话提出跨日关联和归纳。候选默认隔离，后续原话经宿主核验后才能支持或撤销线索。](docs/diagrams/sleep.svg)

虚线框内是一次 `sleep()` 调用。重复整理同一批原话不会给候选增加独立证据。宿主用 `review()` 提交对后续原话的判断，证据不足时，候选继续隔离。已验证的线索也可以被反例撤销。

[编辑睡眠整理图的 Draw.io 源文件](docs/diagrams/sleep.drawio) · [查看十轮睡眠实验](experiments/stage18/report.md)

## 接入真实模型

```bash
python -m pip install ".[experiments]"
python examples/chat.py --integrated
```

运行前在当前进程的环境中设置 `DEEPSEEK_API_KEY`，可用 `YISHENG_MODEL` 指定模型。默认名称与历史实验一致。配置项见 [.env.example](.env.example)，程序不会自动加载 .env。

[在线示例](examples/chat.py)首次运行会下载 BAAI/bge-small-zh-v1.5。对话、被召回的内容、工作区和工具结果会发给 DeepSeek，并产生 API 费用。输入 `/quit` 退出，再次运行会打开 `local/memory.db`。省略 --integrated 时沿用基础引擎和 `local/chat.db`。这个数据库没有加密，归档也不会删除原始交互。请先用虚构材料体验，不要提交个人聊天、密钥或私有资料。

## 一年以后，它还记得什么？

我们用模拟对话从空库连续运行了 1,000 轮。到第 365 天，模型写出了 1,075 条事件和 50 条归纳。它能说出 11 个项目后来澄清的延期原因，却把第 4 轮的对话认成了第一次见面。

| 年末事实题 | 正确 | 直接查看 |
|---|---:|---|
| 项目延期的真实原因 | 11 / 11 | [回答与引用](experiments/stage8/probes/03.json) |
| 读书会的纪念品 | 10 / 11 | [漏掉的蓝色书签](experiments/stage8/probes/06.json) |
| 两位同事指定月份的班次 | 12 / 22 | [错误替代关系](experiments/stage8/shift-audit.json) |
| **共计** | **33 / 44** | [逐题评分](experiments/stage8/scores.json) |

这是一轮特定模拟数据上的观察。44 道题之外还有 8 道开放题，包括[这一年你是怎么认识我的](experiments/stage8/probes/45.json)。最初的关键词评分误计了两条引用其他月份的回答，表中使用逐条复核后的数字。

**当前限制**　工作区曾累积 214 个未关闭任务，12 月平均每轮注入 28,628 个工作区字符。旧事件可能被错误替代，归纳也可能失真。引擎采用本地全量向量扫描、单写入者和明文存储。没有多租户隔离、可靠删除或通用工具授权机制。请把它用于研究和原型验证。

## 深入阅读

[实验目录](experiments/README.md)按问题列出全部阶段。[接口参考](docs/engine.md)保留基础操作协议与可选研究模块说明。[第二十阶段](experiments/stage20/report.md)说明哪些能力已接入、哪些仍需显式调用。

## 仓库导览

| 目录 | 内容 |
|---|---|
| [yisheng/](yisheng/) | 可单独安装的引擎，模型适配器由调用方提供 |
| [examples/](examples/) | 离线示例、可跨会话的在线对话 |
| [experiments/](experiments/README.md) | 第 1 至 20 阶段的代码、报告、轨迹与验证 |
| [tests/](tests/) | 纠正、归档、任务恢复、快照一致性与重启测试 |

安装基础包后可以运行离线验证。

```bash
python -m unittest discover -s tests -v
python experiments/stage8_audit.py
python experiments/stage8_inspect.py 1 99
```

希望改进记忆引擎时，可以从一个可复现的失败问题开始。保留原始快照，另存新结果，说明哪个节点写错、哪个检索环节漏掉了证据，或模型如何引用了错误记录。

## 许可

项目代码采用 [MIT License](LICENSE)。第三方模型权重、模型服务和依赖各自遵循其原有许可或条款。本仓库不包含模型权重。
