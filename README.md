# 忆生 · Yisheng

**记忆不是日志。** 一段经历可以淡出当前对话，也可以在很久以后，被一句话、一种气味或一件未完成的事重新唤起。

忆生是一个实验性的 Python Agent 记忆引擎。它把经历写成可追溯的事件，用向量找回相关片段，将归纳连接到证据，并把工具快照和中断任务保存在 SQLite 里。编码器和对话模型都可以替换。

[运行第一个例子](#hello-world) · [读八阶段实验记录](experiments/README.md) · [看一千轮之后的回答](experiments/stage8/report.md) · [查看接口](docs/engine.md)

**[忆生开发者使用手册](docs/developer-guide.md)** · 单独复制 `engine.py` 接入自己的 Agent，查看方法示例、记忆生命周期和运行流程。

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

## 一条记忆怎样进入下一轮对话

```mermaid
flowchart LR
    U["用户输入"] --> R["语义检索"]
    DB[("SQLite")] --> R
    R --> C["局部历史"]
    DB --> W["工作记忆"]
    W --> A["模型"]
    C --> A
    A --> Y["回答"]
    A --> V["校验证据和编号"]
    A --> T["调用工具"]
    T --> V
    V --> DB
```

用户把薄荷搬到了南阳台。旧位置仍然保存在历史节点中，普通检索会跟随替代关系走向新位置。这样的处理适合回答「现在放在哪儿」，也解释了引擎为什么容易答错「三个月前放在哪儿」。

## 接入真实模型

```bash
python -m pip install ".[experiments]"
python examples/chat.py
```

运行前在当前进程的环境中设置 `DEEPSEEK_API_KEY`，可用 `YISHENG_MODEL` 指定模型。默认名称与历史实验一致。配置项见 [.env.example](.env.example)，程序不会自动加载 .env。

[在线示例](examples/chat.py)首次运行会下载 BAAI/bge-small-zh-v1.5。对话、被召回的内容、工作区和工具结果会发给 DeepSeek，并产生 API 费用。输入 `/quit` 退出，再次运行会打开 `local/chat.db`。这个数据库没有加密，归档也不会删除原始交互。请先用虚构材料体验，不要提交个人聊天、密钥或私有资料。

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

## 第九阶段 · 按需加载和历史检索

将示例里的导入换成 `from yisheng import WindowedEngine as Engine` 即可试用。默认引擎和第八阶段快照保持原样。

[离线回放报告](experiments/stage9/report.md)记录了 1,000 轮工作区变化和 44 道历史题。每轮工作区平均从 13,594.5 个字符降到 249.5 个。首次上下文包含目标原话的题数从 31 增至 44。题目参与过调试，尚未用新题或真实模型回答验证。

## 仓库导览

| 目录 | 内容 |
|---|---|
| [yisheng/](yisheng/) | 可单独安装的引擎，模型适配器由调用方提供 |
| [examples/](examples/) | 离线示例、可跨会话的在线对话 |
| [experiments/](experiments/README.md) | 八阶段源码、原始结果、报告和 SQLite 快照 |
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
