"""Offline interview transcript with citations next to each answer."""

from .interview import HERE, Q, pack, read, record


def render():
    hits = [n for row in read(HERE / "hits.json") for n in row]
    arms = {"完整对话": "full", "睡眠前": "before", "睡眠后": "after"}
    data = {name: read(HERE / f"{key}.json") for name, key in arms.items()}
    lines = [
        "# 年末访谈原文",
        "",
        "轮号来自模拟年度对话。每道题依次列出三组回答，随后列出引用的历史记录。",
        "",
    ]
    for name, d in data.items():
        assert d["ids"] == pack(arms[name], hits)[0]
        assert set(d["out"]) == {str(i) for i in range(1, len(Q) + 1)}
        lines.append(
            f"- {name} · {len(d['ids'])} 轮 · 输入 {d['usage'][0]} / 输出 {d['usage'][1]} Token"
        )
    for i, q in enumerate(Q, 1):
        lines.extend(["", f"## {i}. {q}", ""])
        cited = set()
        for name, d in data.items():
            x = d["out"][str(i)]
            refs = x["refs"]
            missing = set(refs) - set(d["ids"])
            if missing:
                print("unseen", name, i, missing)
            cited.update(refs)
            lines.extend(
                [
                    f"**{name}**　{x['answer']}",
                    "",
                    f"引用轮号 {refs}"
                    + (f"（输入中未提供 {sorted(missing)}）" if missing else ""),
                    "",
                ]
            )
        for n in sorted(cited):
            if 1 <= n <= 1000:
                _, day, user, assistant = record(n)[:4]
                lines.append(f"- {n}（{day}）用户「{user}」　助手「{assistant}」")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (HERE / "answers.md").write_text(render(), encoding="utf8")
