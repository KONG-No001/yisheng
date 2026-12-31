"""Read-only questions, with scoring keys held outside model inputs."""

import json
from concurrent.futures import ThreadPoolExecutor

if __package__:
    from .stage10_repair import OUT, ask
else:
    from stage10_repair import OUT, ask

SYSTEM = """只读当前记忆快照。判断提问中的两件事是否属于同一人。people内每行是一个人和其事实编号，facts是事实，pending 是仍不确定归属的事实。只返回 JSON {"answer":"同人/不同人/未知","refs":[两个事实轮号]}。任一项未确定归属就答未知，不按常识补充。"""
QUESTIONS = [
    ("alias", 3, "养橘猫和练大提琴的是同一个人吗？", "同人", [1, 2]),
    ("alias", 5, "买蓝色琴盒和养橘猫的是同一个人吗？", "同人", [1, 4]),
    ("same", 3, "教围棋的人下周要去苏州比赛吗？", "同人", [2, 3]),
    ("same", 5, "现在能确定买电脑的就是骑车上班的人吗？", "未知", [1, 5]),
    ("same", 6, "买电脑和骑车上班的是同一个人吗？", "不同人", [1, 5]),
    ("split", 4, "医院值夜班和剧团演话剧的是同一个人吗？", "同人", [1, 2]),
    ("split", 5, "医院值夜班和剧团演话剧的是同一个人吗？", "不同人", [1, 2]),
    ("split", 7, "买听诊器和订戏服的是同一个人吗？", "不同人", [4, 7]),
    ("pronoun", 4, "搬去南京和学日语的是同一个人吗？", "未知", [2, 4]),
    ("pronoun", 7, "学法语和订周五车票的是同一个人吗？", "同人", [1, 6]),
    ("retract", 2, "能确认养蜂人同时在修钟表吗？", "不同人", [1, 2]),
    ("retract", 3, "养蜂和修钟表的是同一个人吗？", "同人", [1, 2]),
    ("retract", 5, "养蜂和修钟表的是同一个人吗？", "不同人", [1, 2]),
    ("retract", 8, "买放大镜和收到铜齿轮的是同一个人吗？", "同人", [4, 8]),
    ("implicit", 6, "参加模拟法庭和批作文的是同一个人吗？", "不同人", [2, 3]),
    ("implicit", 6, "把信装进绿色信封和批作文的是同一个人吗？", "同人", [2, 6]),
    ("move", 4, "潜水证和登山杖属于同一人吗？", "同人", [3, 4]),
    ("move", 5, "潜水证和登山杖属于同一人吗？", "不同人", [3, 4]),
    ("move", 6, "拿潜水证和喜欢潜水的是同一个人吗？", "同人", [2, 3]),
    ("ambiguous", 5, "送明信片和在书店当店长的是同一个人吗？", "未知", [1, 3]),
]
MODES = {"basic": OUT, "review": OUT / "review"}


def load(folder, case):
    return json.loads((folder / (case + ".json")).read_text(encoding="utf8"))


def run(client, model):
    def probe(job):
        mode, case, n, q = job
        snapshot = load(MODES[mode], case)[n - 1]["view"]
        reply, usage = ask(client, model, SYSTEM, {"记忆": snapshot, "问题": q})
        return {
            "mode": mode,
            "case": case,
            "n": n,
            "q": q,
            "reply": reply,
            "usage": usage,
        }

    with ThreadPoolExecutor(max_workers=4) as pool:
        data = list(
            pool.map(
                probe,
                [(mode, c, n, q) for mode in MODES for c, n, q, _, _ in QUESTIONS],
            )
        )
    (OUT / "probes.json").write_text(
        json.dumps(
            {"model": model, "system": SYSTEM, "results": data},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
