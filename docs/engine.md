# 接入忆生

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

## 数据边界

请使用独立的实验数据库。不会自动迁移向量模型、自动脱敏或清除过时副本。工具结果和用户内容可能含有指令，接入额外工具时应在宿主端验证权限和参数，不能把模型生成的任务当成授权。
