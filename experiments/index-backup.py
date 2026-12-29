import argparse
import json
import sys



from demo import TOOLS, initial_messages, recall

from settings import make_client, model
client = make_client()

def show(label, value):
    print(f"\n=== {label} ===", flush=True)
    print(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2), flush=True)


def execute_tool(call):
    """工具错误也返回给模型，让它有机会修正参数。"""
    if call.function.name != "recall":
        return "工具错误：只支持 recall。"
    try:
        arguments = json.loads(call.function.arguments)
        if not isinstance(arguments, dict) or set(arguments) != {"id"}:
            return '工具错误：参数必须为 {"id": "记忆编号"}。'
        if not isinstance(arguments["id"], str):
            return "工具错误：id 必须是字符串。"
        return recall(arguments["id"])
    except json.JSONDecodeError:
        return "工具错误：arguments 不是有效 JSON。"
    except KeyError:
        return "工具错误：记忆编号不存在，请使用已提供的关联编号。"


def run(question, max_rounds):
    messages = initial_messages()
    messages[1]["content"] = question
    recalled = []
    for round_number in range(1, max_rounds + 1):
        request = {
            "model": model,
            "messages": messages,
            "tools": TOOLS,
            "tool_choice": "auto",
            "max_tokens": 4096,
        }
        show(f"第 {round_number} 轮：完整请求上下文", request)
        response = client.chat.completions.create(**request)
        choice = response.choices[0]
        message = choice.message
        # 保留工具调用与供应商返回的 reasoning_content，供下一轮原样回传。
        assistant = message.model_dump(exclude_none=True)
        messages.append(assistant)
        show(f"第 {round_number} 轮：模型响应", {
            "message": assistant,
            "finish_reason": choice.finish_reason,
        })
        if choice.finish_reason not in ("stop", "tool_calls"):
            show("未正常完成", f"finish_reason={choice.finish_reason}，不把截断或异常结果当作最终回复。")
            return False
        if not message.tool_calls:
            if not message.content:
                show("未正常完成", "模型没有返回正文或工具调用。")
                return False
            show("实际 recall 调用顺序", recalled)
            show("最终回复", message.content)
            return True
        for call in message.tool_calls:
            result = execute_tool(call)
            recalled.append({"name": call.function.name, "arguments": call.function.arguments})
            tool_message = {"role": "tool", "tool_call_id": call.id, "content": result}
            messages.append(tool_message)
            show(f"执行 {call.function.name} 后：追加到上下文的工具结果", tool_message)

    show("达到轮次上限", f"已请求 {max_rounds} 轮，模型仍在调用工具，尚无最终回复。")
    return False


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="真实模型自主 recall：打印每轮上下文和最终回复。")
    parser.add_argument("--question", default="今天你吃饭了吗？")
    parser.add_argument("--max-rounds", type=int, default=6)
    args = parser.parse_args()
    if args.max_rounds < 1:
        parser.error("--max-rounds 必须大于 0")
    try:
        success = run(args.question, args.max_rounds)
    except Exception as error:
        print(f"请求失败：{error}", file=sys.stderr)
        raise SystemExit(1)
    if not success:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
