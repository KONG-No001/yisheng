"""Incremental identity index. Only past, accepted mentions can supply an ID."""


class IdentityBook:
    def __init__(self):
        self.names = {}
        self.last = {}
        self.shifts = {}
        self.turn = 0

    def apply(self, n, text, proposal):
        if n != self.turn + 1:
            raise ValueError("nonsequential turn")
        self.turn = n
        events = []
        for name, fields in proposal.items():
            if (
                not name.strip()
                or name not in text
                or not isinstance(fields, list)
                or len(fields) != 3
            ):
                events.append({"rejected": name})
                continue
            proposed, role, shift = fields
            existing = next((k for k, v in self.names.items() if name == v), None)
            key = existing or len(self.names) + 1
            self.names[key] = name
            event = {
                "id": key,
                "name": name,
                "role": role,
                "previous": self.last.get(key),
                "accepted_link": str(proposed) == str(existing or 0),
            }
            self.last[key] = n
            if shift:
                if self.valid_shift(text, shift, len(proposal)):
                    event.update(shift=shift, previous_shift=self.shifts.get(key))
                    self.shifts[key] = n
                else:
                    event["uncertain_shift"] = shift
            events.append(event)
        return events

    @staticmethod
    def valid_shift(text, shift, count):
        return (
            isinstance(shift, str)
            and shift.endswith("班")
            and shift in text
            and count == 1
            and text.count("班") == 1
            and "?" not in text
            and "？" not in text
        )


class CheckedIdentityBook(IdentityBook):
    """Filter proposals before indexing. Replay uses its own compact ID namespace."""

    pronouns = frozenset(
        [
            "我",
            "我们",
            "你",
            "你们",
            "您",
            "他",
            "她",
            "它",
            "他们",
            "她们",
            "用户",
            "助手",
            "自己",
            "本人",
        ]
    )
    roles = frozenset(("说话人", "同行", "访客", "本人", "其他"))

    def apply(self, n, text, proposal):
        import re

        accepted = {}
        rejected = []
        for name, fields in proposal.items():
            if (
                not isinstance(name, str)
                or not name.strip()
                or name not in text
                or name in self.pronouns
                or not isinstance(fields, list)
                or len(fields) != 3
                or not isinstance(fields[1], str)
                or fields[1] not in self.roles
                or not isinstance(fields[2], str)
                or re.search(
                    re.escape(name) + r"(?:项目|公司|读书会|工作室|协会|俱乐部|小组)",
                    text,
                )
                or (
                    fields[1] == "其他"
                    and not fields[2]
                    and name not in self.names.values()
                )
            ):
                rejected.append({"rejected": name})
                continue
            accepted[name] = fields
        return super().apply(n, text, accepted) + rejected

    @staticmethod
    def valid_shift(text, shift, count):
        import re

        shifts = re.findall(r"(?:通宵|早夜|大夜|小夜|早|中|晚|白|夜|日)班", text)
        return (
            count == 1
            and shifts == [shift]
            and not re.search(
                r"[?？]|不是|没上|不再|可能|据说|听说|是否|好像|不确定", text
            )
        )
