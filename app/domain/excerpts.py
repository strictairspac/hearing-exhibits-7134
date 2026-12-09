from collections import Counter
from dataclasses import dataclass
import re
import unicodedata


WORD = re.compile(r"[^\W_]+", re.UNICODE)
DOCKET = re.compile(r"\d{2}-H\d{2,5}")
PARSER = re.compile(r'"([^"\n]+)"|([^\s"]+)')


@dataclass(frozen=True)
class Expression:
    tokens: tuple[str, ...]
    prefix: bool = False
    phrase: bool = False

    def matches(self, tokens):
        if self.prefix:
            return any(token.startswith(self.tokens[0]) for token in tokens)
        if self.phrase:
            size = len(self.tokens)
            return any(tuple(tokens[index:index + size]) == self.tokens for index in range(len(tokens) - size + 1))
        return self.tokens[0] in tokens


def words(value):
    if not isinstance(value, str):
        raise ValueError("附件正文或搜索词须是字符串")
    return WORD.findall(unicodedata.normalize("NFKC", value).casefold())


def parse(query, minimum):
    if not isinstance(query, str) or len(query) > 320 or query.count('"') % 2:
        raise ValueError("检索语句无效，检查引号和长度")
    expressions = []
    for match in PARSER.finditer(query):
        raw = match.group(1) or match.group(2)
        tokens = tuple(words(raw))
        if not tokens:
            continue
        if match.group(1):
            expressions.append(Expression(tokens, phrase=True))
        elif raw.endswith("*"):
            if len(tokens) != 1 or len(tokens[0]) < minimum:
                raise ValueError("前缀过短或包含多个词")
            expressions.append(Expression(tokens, prefix=True))
        else:
            expressions.extend(Expression((token,)) for token in tokens)
    return tuple(dict.fromkeys(expressions))


def docket_id(value):
    if not isinstance(value, str) or not DOCKET.fullmatch(value.upper()):
        raise ValueError("请输入有效的听证案号")
    return value.upper()


def valid_record(row):
    try:
        docket_id(row.get("docket"))
        first, last = row["first"], row["last"]
        return (type(first) is int and type(last) is int and 1 <= first <= last <= 5000
                and row["state"] in ("public", "sealed", "withdrawn")
                and type(row["revision"]) is int and row["revision"] >= 1
                and isinstance(row["text"], str) and isinstance(row["title"], str)
                and row["type"] in ("map", "statement", "reply"))
    except (KeyError, ValueError):
        return False


def relevance(row, expressions):
    name = words(row["title"])
    body = words(row["text"])
    matched = []
    frequencies = Counter(body)
    score = 0
    for expression in expressions:
        in_title = expression.matches(name)
        in_text = expression.matches(body)
        if not in_title and not in_text:
            return None
        score += 5 * in_title + 2 * in_text
        if expression.phrase:
            score += len(expression.tokens) * 2
        if not expression.prefix and not expression.phrase:
            score += min(3, frequencies[expression.tokens[0]])
        matched.append({"words": expression.tokens, "field": "title" if in_title else "text"})
    return score, matched
