import re


def clean_text(text: str) -> str:
    """清洗文本: 去除多余空白、控制字符"""
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    text = re.sub(r"\t", " ", text)
    text = re.sub(r" +", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def detect_heading_level(text: str) -> int | None:
    """从单行文本检测标题层级。返回 1-3，非标题返回 None。"""
    t = text.strip()
    if not t:
        return None
    if re.match(r"第[零一二三四五六七八九十百千]+章\s", t):
        return 1
    if re.match(r"第[零一二三四五六七八九十百千]+节\s", t):
        return 2
    m = re.match(r"^(#{1,4})\s", t)
    if m:
        return len(m.group(1))
    if re.match(r"[（(][一二三四五六七八九十]+[）)]\s", t):
        return 2
    if re.match(r"[一二三四五六七八九十]+[\.、．]", t):
        return 1
    m = re.match(r"(\d+(?:\.\d+)*)\s", t)
    if m:
        return min(m.group(1).count(".") + 1, 3)
    return None

