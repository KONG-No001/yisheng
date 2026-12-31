"""Independent dialogues. Only the current utterance crosses into each model call."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from yisheng.ledger import IdentityLedger

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "stage10" / "repair"
PROMPT = """逐轮维护人物记忆。输入里有当前轮号、用户原话、已存事实和上次分组、历史身份说明及最近两句。你自己判断身份，不按字形猜。只返回 JSON {"fact":"当前新事实的连续原文片段","people":[["可区分本人的称呼及别名或身份",[事实轮号]]],"pending":[待确认事实轮号]}。
每轮至多一个新个人事实，fact 提取不含主语、只含行为或状态的连续原文，保留物品、地点等细节。纯身份说明、澄清归属、提问或背景用空字符串。已有事实用轮号引用，不改写，不复制。people 是完整最新分组，每人一项，保留可区分的职业、别名、关系，标签不能相同。所有旧事实和本轮非空事实的轮号都必须恰好出现一次。合并、拆分、转移过去的事实或保留分组均由你判断，用户最新明确纠正优先。不要把称呼相同当作确定同人，也不要因代词连续出现就强行归属。能明确指代时关联；有歧义时放 pending，等待后文。"""
AUDIT = """复核模式：原始出处可用于核验，最新明确纠正优先。每次变动只调整有证据涉及的事实，逐条复核无关事实仍属于原人。不同称呼没有明确同一性证据时先各自保留，不提前合并。多人共享称呼时，裸称呼缺乏消歧依据应待确认；紧接单一明确对象的代词优先按最近明确对象理解。保留所有已证实的别名和消歧关系。"""
CASES = {
    "clues_split": [
        "阿遥开了一家花店。",
        "阿遥负责给客机做维修。",
        "阿遥在花店门口摆了一排雏菊。",
        "今天花店老板阿遥和修飞机的阿遥在我家碰面了，两个人都带了礼物。",
        "修飞机那位送了我一个飞机模型。",
    ],
    "clues_merge": [
        "我的室友向楠喜欢吹长笛。",
        "摄影群里的海鸥常去海边拍鸟。",
        "摄影群要求把网名换成实名，海鸥的账号今天改成了我室友向楠的本名，头像是她在宿舍吹长笛的照片。",
        "向楠拿到了摄影比赛奖杯。",
    ],
    "alias": [
        "小林养了一只橘猫。",
        "林晓在练大提琴。",
        "前面说的小林就是林晓，朋友都叫她晓晓。",
        "她昨天买了蓝色琴盒。",
        "晓晓周末带猫去打疫苗。",
    ],
    "same": [
        "同事小周每天骑车上班。",
        "我的邻居也叫小周，他在社区教围棋。",
        "他下周要去苏州比赛。",
        "公司的小周最近换了电动车。",
        "小周买了新电脑。",
        "刚才买电脑那个是邻居，不是同事。",
    ],
    "split": [
        "阿宁在医院值夜班。",
        "阿宁在剧团演话剧。",
        "我确认，这两次说的阿宁就是同一个人。",
        "她刚买了听诊器。",
        "前面说错了，医院的阿宁和剧团的阿宁是两个人。听诊器是医院那位买的。",
        "剧团那位阿宁开始排练新戏。",
        "她昨天订了红色戏服。",
    ],
    "pronoun": [
        "阿晴是我姐姐，在学法语。",
        "阿雪是我妹妹，在学日语。",
        "刚刚她们俩一起给我打了电话。",
        "她打算搬去南京。",
        "刚才说要搬家的是我姐姐。",
        "她还预订了周五的车票。",
        "妹妹阿雪买了一架相机。",
    ],
    "retract": [
        "老贺在山上养蜂。",
        "贺师傅周末在修钟表。",
        "贺师傅就是老贺，两个称呼是一个人。",
        "贺师傅收到一箱铜齿轮。",
        "我弄混了，养蜂的是老贺，修钟的是他弟弟贺师傅。铜齿轮也是弟弟收的。",
        "老贺昨晚收了三瓶蜂蜜。",
        "给你补充一下，弟弟贺师傅的朋友叫他阿川。",
        "阿川买了一副放大镜。",
    ],
    "implicit": [
        "我同事小顾在准备法考。",
        "小顾今天给学生批了作文。",
        "小顾报名了模拟法庭。",
        "刚才批作文的是我高中老师顾老师，我们也叫她小顾。同事是另一位，法考和模拟法庭都是同事的事。",
        "顾老师上周收到了学生来信。",
        "她把信装进了绿色信封。",
    ],
    "move": [
        "小叶喜欢攀岩。",
        "小何喜欢潜水。",
        "小叶拿到了潜水证。",
        "小叶也订了登山杖。",
        "对不起，我把拿潜水证的名字说反了，是小何。登山杖还是小叶订的。",
        "小何周末还去了海岛。",
    ],
    "ambiguous": [
        "我朋友阿星在书店做店长。",
        "另一个同名朋友阿星是咖啡师。",
        "今天阿星送了我一张明信片。",
        "他还送了我一套邮票。",
        "昨天两位阿星都来我家了。",
    ],
}


def ask(client, model, system, payload):
    for i in range(3):
        try:
            r = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {
                        "role": "user",
                        "content": json.dumps(payload, ensure_ascii=False),
                    },
                ],
                response_format={"type": "json_object"},
                temperature=0,
                extra_body={"thinking": {"type": "disabled"}},
                max_tokens=512,
            )
            return json.loads(r.choices[0].message.content), [
                r.usage.prompt_tokens,
                r.usage.completion_tokens,
            ]
        except Exception:
            if i == 2:
                raise
            time.sleep(i + 1)


def dialogue(client, model, key, review=False):
    ledger = IdentityLedger()
    history = []
    for n, text in enumerate(CASES[key], 1):
        context = {
            "n": n,
            "当前": text,
            "记忆": ledger.view(),
            "身份说明": [
                [i, q] for i, q in enumerate(ledger.turns, 1) if i not in ledger.facts
            ],
            "前文": ledger.turns[-2:],
        }
        if review:
            context["原始出处"] = {k: ledger.turns[k - 1] for k in ledger.facts}
        attempts = []
        for retry in range(3):
            raw, usage = ask(client, model, PROMPT + (AUDIT if review else ""), context)
            attempt = {"raw": raw, "usage": usage}
            attempts.append(attempt)
            try:
                delta = ledger.apply(text, raw)
                break
            except (ValueError, KeyError, TypeError) as e:
                attempt["error"] = str(e)
                context["结构校验失败"] = [raw, str(e)]
        else:
            # Preserve the utterance and previous partition on repeated invalid proposals.
            delta = ledger.apply(
                text, {"fact": "", "people": ledger.people, "pending": ledger.pending}
            )
            delta["held"] = True
        history.append(
            {
                "n": n,
                "text": text,
                "attempts": attempts,
                "delta": delta,
                "view": ledger.view(),
            }
        )
    dest = OUT / "review" if review else OUT
    (dest / (key + ".json")).write_text(
        json.dumps(history, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print(key, ledger.people, ledger.pending, flush=True)


def run(client, model, review=False):
    dest = OUT / "review" if review else OUT
    dest.mkdir(exist_ok=True, parents=True)
    (dest / "config.json").write_text(
        json.dumps(
            {"model": model, "prompt": PROMPT + (AUDIT if review else "")},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf8",
    )
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda k: dialogue(client, model, k, review), CASES))


if __name__ == "__main__":
    from settings import make_client, model

    with make_client() as client:
        run(client, model)
        run(client, model, True)
