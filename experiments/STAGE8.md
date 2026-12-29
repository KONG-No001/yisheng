# 第八阶段 · 统一记忆引擎

在 `experiments` 目录运行。原有七个实验保留为独立基线。引擎放在 [yisheng/engine.py](../yisheng/engine.py)，通过构造参数注入编码器、JSON 对话模型和本地资料库。实验使用本机 BGE、小型模拟文库和已有 DeepSeek 客户端配置。没有把旧数据库或评分答案传给模型。

## 读取结果

- [年末报告和完整回答](stage8/report.md)
- [第 1 至 1,000 轮问答及操作计数](stage8/turns.json)
- [记忆节点](stage8/nodes.json)、[关系](stage8/edges.json)、[工作记忆和工具快照](stage8/work-and-tools.json)
- [被拒操作](stage8/rejected.json)、[排班替代检查](stage8/shift-audit.json)

在命令行运行以下离线命令，按轮次查看实际输入和工具操作。输入里原有的工作区可能很长。

```powershell
python stage8_inspect.py 1 20 62 99
python stage8_audit.py
python stage8_report.py
python -m unittest discover -s ../tests
```

## 运行

```powershell
python stage8.py
python stage8_eval.py
python stage8_report.py
```

前两条在缺少记录时会调用付费模型，跑完自动复用。每轮结束把原始交互、状态增量、节点和向量放进同一个 SQLite 事务。进程中断后重新运行会核对已经提交的用户输入，接着上一个完整轮次运行。如果想独立重跑，用新的实验目录保存副本，避免混合不同运行。不要同时启动多个写入进程。

## 调用方式

```python
from pathlib import Path
from stage8 import engine

agent = engine(Path("personal-test.db"))
print(agent.observe("2025-01-01", "今天路过旧车站，闻到了烤红薯的味道。"))
print(agent.recall("地瓜的香味"))
print(agent.context("2025-02-01", "那次去车站的事还记得吗？"))
agent.db.close()
```

- `observe(day, user)` 在一次交互里检索、调用模型、处理工具请求、落库。按顺序输入 ISO 日期。每 20 轮触发一次 `reflect`。日常回答与整理均由模型提交操作，`consolidate` 负责检查原话、关联和状态。直接调用内部操作不会独立落库。
- `recall(query)` 返回节点 ID，`context(day, query)` 返回当前局部节点、日期和工作区。find 供模型自主追查。旧状态跳转至新状态，历史版本仍保存在 SQLite。此版本没有给历史问法单独的读取路线。
- M 是事件或归纳，T 是模型命名的任务，O 是模型选择留存的观察，CT 是带有快照引用的卡片。模型在 JSON 里提出工具名和参数，宿主执行本地操作。制卡由引擎按任务快照逐字复制。成品是 SQLite 的 data 表中一条持久记录。
- 使用 `sqlite3`、NumPy、sentence-transformers 及项目已有的 OpenAI 兼容客户端。year.db 保存审计数据，运行记忆检索不会搜索完整问答日志。工具上下文、模拟原文与模型输出均以本地明文或 zlib 压缩存储，限实验样本。
- 评测程序只读冻结网络，年度查询与用户输入分开。输出中的“年末回答”允许观察模型实际表现，而准确性还应对照原始证据独立核查。测试期模型未被微调。
