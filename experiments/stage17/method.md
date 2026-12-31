# 第十七阶段复核方法

## 回放

从 [第八阶段 1000 条用户输入](../stage8/inputs.json) 开始，2025 年 365 天，按存档顺序逐轮写入空白 SQLite。使用第十五阶段同一份可变版本的工具资料库和同一生成策略。模型为 deepseek-v4-flash，关闭思考，温度 0，本地 BGE 中文归一化向量 512 维。引擎不接收参考答案、评测标签或姓名表。原始生成操作和程序校验结果分开保留。日常 observe 的上下文读取继续沿用第十四、十五阶段的经历网络，第十六阶段混合检索与新增主体限定用于只读回访。没有把回访答案写回。旧库只参与对照和独立故障复测。

[写入模块](../../yisheng/isolated.py)以中文短句规则识别显式排班，解析人物称呼、属性、班次和月份。结构化排班直接绑定当轮原话，替换目标由程序按同名同属性选择。早于当前月份的记录不能覆盖较新的状态。同月按陈述先后处理。模型没有提出替代也会维护状态链，因此排班正确率反映程序与模型的组合。原话保留在 E 节点，结构化状态保留在 M 节点。冷藏不代表已经失效。

其他事实的姓名与替代校验是保守的启发式规则，约束强度不同。对声称具体班次但缺乏明确依据的摘要和归纳尤其保守。人物名从文本中提取，暂未实现同名异人消歧、别名归并或可靠的跨轮代词解析。另用未参与年测的人名做了转述和否定测试，收紧转述识别后核对过全部 1000 句，actor 和 shift_state 输出不变。

## 对照

|组别|库|读取方式|
|---|---|---|
|A|第十五阶段的年度快照|第十六阶段混合检索与时间回查|
|B|新库|相同混合检索与时间回查|
|C|新库|排班问题先按明确人名、属性和时段取状态记录，其他问题沿用混合检索|

按前缀重建当时可见节点，沿用原有向量。每组同一提示词、回访日期、问题、最多四条候选和 900 字符。C 可以只返回一条明确记录或空集合。上下文中出现另一人属于暴露，不自动计错。A、B 的写入生成独立，模型输出本身可能波动。B 与 C 共用新库，更适合判断限定读取的作用。

- 每组 52 次独立回答。2 至 12 月底的当前班次共 22 道，年末指定月份历史班次 22 道，第 30 轮及 3、6、9、12 月底复问 1 月换班共 5 次。年末再问两人最新班次、无排班依据的人、无指代上下文的“他”。
- 以源对话轮次和答案中的班次词共同核对，再检查回复中的人物对应和未知题。主实验冻结初版数字月份解析。发现“一月份”未被解析后，保留原结果，仅对受影响的五次只读回访追加中文月份测试。当前 SubjectIndex 默认开启补丁。
- 将旧库 24 次与班次有关的原始操作逐条应用于各次旧图的写入前状态，保留旧 ID，通过当时的原文为旧排班节点补上主体和属性标记。每次独立执行，不串联结果。没有事后更改年度实验库。
- 复测第十六阶段 230 条带日场景及 22 条项目和纪念品问题，仅统计目标 E 节点进入前四条的次数，不重新生成问答。

## 使用

```python
from yisheng.isolated import IsolatedEngine
from yisheng.subject_index import SubjectIndex

with IsolatedEngine(path, encode, generate, library) as memory:
    memory.observe("2025-02-02", "2月排班表出来了，小林现在上晚班。")
    memory.observe("2025-02-03", "2月排班表出来了，小琳现在上早班。")
    index = SubjectIndex(memory)
    quotes = index.recall("小林现在上什么班？", year=2025)
```

使用新库。旧库不会自动补主体。SubjectIndex 是只读快照，新增交互后应重建。没有按姓名定位到明确排班时，限定查询可以返回空，由上层决定是否追问。

## 复现

在仓库根目录执行。离线复核只需要项目及 numpy，压缩日志由 zlib 解压为 UTF-8 JSON，每轮依次保存回复和 trace。审计使用的正则和参考答案只读取已生成结果。

```sh
python -m experiments.stage17.audit
python -m experiments.stage17.challenge
python -m experiments.stage17.score
python -m unittest discover -s tests
```

在线重跑会消耗模型用量。使用独立副本并在本目录仅保留 Python 源码，避免续跑旧数据。安装项目 experiments 可选依赖，设置 DEEPSEEK_API_KEY 和本地模型路径 YISHENG_BGE。第十五阶段原 SQLite 不在时会从其压缩日志恢复节点并重新编码，微小数值差异可能影响排名。第十六阶段的查询向量缓存应与当前模型一致。

```sh
python -m experiments.stage17.year
python -m experiments.stage17.audit --export
python -m experiments.stage17.qa
python -m experiments.stage17.calendar_probe
python -m experiments.stage17.challenge
python -m experiments.stage17.regression
python -m experiments.stage17.score
```
