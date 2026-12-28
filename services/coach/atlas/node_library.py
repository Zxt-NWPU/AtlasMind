"""Resolve per-node reading lists from server-owned references, never model URLs."""

import re
from urllib.parse import parse_qs, urlsplit

from pydantic import Field

from . import catalog, handbook
from .domain import Record, Short, assessment_scope, check
from .retrieval import terms


class Topics(Record):
    topics: list[Short] = Field(min_length=1, max_length=8)


PANDAS = "https://pandas.pydata.org/docs/"
INTRO = PANDAS + "getting_started/intro_tutorials/"
PYTHON = "https://docs.python.org/zh-cn/3/tutorial/"
# Keep the domain and operation separate. A bare word like “筛选” is ambiguous.
MANUALS = (
    (
        "pandas|dataframe|read_csv",
        "read_csv|csv|读写|读入|读取|加载|导入",
        "pandas · 读写表格",
        INTRO + "02_read_write.html",
        "读入文件后核对行数与列类型。",
    ),
    (
        "pandas|dataframe|iloc",
        "筛选|过滤|选择|选取|提取|子集|切片|iloc|\\.loc",
        "pandas · 选取行和列",
        INTRO + "03_subset_data.html",
        "用布尔条件选行，再指定需要的列。",
    ),
    (
        "pandas|dataframe|groupby",
        "groupby|分组|聚合|汇总|描述统计",
        "pandas · 分组统计",
        INTRO + "06_calculate_statistics.html",
        "按一个类别分组，核对各组均值。",
    ),
    (
        "pandas|dataframe|dropna|fillna",
        "缺失|空值|dropna|fillna",
        "pandas · 处理缺失值",
        PANDAS + "user_guide/missing_data.html",
        "比较删除与填补对有效行数的影响。",
    ),
    (
        "python",
        "循环|控制流|条件分支|函数定义",
        "Python · 控制流",
        PYTHON + "controlflow.html",
        "先预测循环退出的条件，再运行示例。",
    ),
    (
        "python",
        "字典|列表|元组|推导式",
        "Python · 数据结构",
        PYTHON + "datastructures.html",
        "用同一组数据比较列表与字典的取值方式。",
    ),
    (
        "flex|弹性盒|弹性布局",
        "flex|弹性盒|弹性布局",
        "MDN · 弹性布局",
        "https://developer.mozilla.org/zh-CN/docs/Web/CSS/CSS_flexible_box_layout/Basic_concepts_of_flexbox",
        "切换主轴方向后检查两条轴上的对齐效果。",
    ),
    (
        "audacity",
        "找拍|节拍|拍点|beat finder",
        "Audacity · 查找节拍",
        "https://manual.audacityteam.org/man/beat_finder.html",
        "对比自动标注和手动听辨的起拍位置。",
    ),
    (
        "zotero",
        "引文|引用|参考文献|word",
        "Zotero · 在 Word 中引用文献",
        "https://www.zotero.org/support/word_processor_plugin_usage",
        "插入一条引文，刷新文末参考文献。",
    ),
)


def manuals(context, task):
    for subject, operation, title, url, summary in MANUALS:
        if re.search(subject, context + " " + task, re.I) and re.search(
            operation, task, re.I
        ):
            yield dict(title=title, url=url, summary=summary)


def material(row, focus=None):
    url = row.get("url") or ""
    title = (row.get("title") or "").strip()
    if not title or len(url) > 2048 or re.search(r"[\s\\\x00-\x1f\x7f]", url):
        return None
    try:
        p = urlsplit(url)
        host = (p.hostname or "").lower()
        if (
            p.scheme != "https"
            or p.username is not None
            or p.port not in (443, None)
            or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,63}", host)
            or host.endswith((".local", ".internal", ".localhost"))
        ):
            return None
    except ValueError:
        return None
    link = dict(title=title[:160], url=url, host=host)
    if focus:
        link["focus"] = focus
    return link


def video_page(link):
    host = link["host"].removeprefix("www.").removeprefix("m.")
    page = urlsplit(link["url"])
    if host == "bilibili.com":
        return bool(re.fullmatch(r"/video/(?:BV[\w]{10}|av\d+)/?", page.path))
    if host in ("youtube.com", "youtu.be"):
        if host == "youtube.com" and page.path == "/watch":
            key = parse_qs(page.query).get("v", [""])[0]
        else:
            key = page.path.removeprefix("/shorts/" if host == "youtube.com" else "/")
        return bool(re.fullmatch(r"[\w-]{11}", key, re.ASCII))
    return host == "ted.com" and bool(re.fullmatch(r"/talks/[\w-]+/?", page.path))


def conversation_links(decision, refs):
    """Return presentation hints only. Keep original citation numbering."""
    if not decision or decision._probe or decision.action not in ("teach", "create", "revise"):
        return []
    plain = re.sub(r"\x60[^\x60]*\x60", "", decision.reply)
    numbers = decision.learning_links or [
        int(n) for n in re.findall(r"\[(\d{1,2})\]", plain)
    ]
    links, seen = [], set()
    for index in numbers:
        if not 1 <= index <= len(refs):
            continue
        item = material(refs[index - 1])
        if not item or item["url"] in seen:
            continue
        seen.add(item["url"])
        links.append(dict(source=index, kind="video" if video_page(item) else "read"))
        if len(links) == 2:
            break
    return links


def tokens(text):
    return {
        t
        for t in terms(text)
        if len(t) > 1
        and t
        not in {
            "练习",
            "训练",
            "基础",
            "使用",
            "入门",
            "完成",
            "掌握",
            "如何",
            "方法",
            "示例",
            "教程",
            "进行",
            "应用",
        }
    }


def match(request, refs, context=""):
    """One local lookup. Existing web results keep their original citation indices."""
    docs = [
        (i, tokens(row["title"]), tokens(row.get("summary", "")))
        for i, row in enumerate(refs, 1)
        if material(row)
    ]
    groups = []
    for topic in dict.fromkeys(request.topics):
        query = tokens(topic)
        ranked = []
        for i, title, body in docs:
            overlap = title & query
            if overlap:
                ranked.append((3 * len(overlap) + len(query & body), i))
        picks = [i for _, i in sorted(ranked, key=lambda p: -p[0])[:2]]
        candidates = list(manuals(context, topic))[:2]
        if not candidates:
            for key in handbook.recommend("", topic, limit=1):
                card = handbook.CARDS[key]
                candidates.append(
                    dict(title=card.title, summary=card.note, url=card.url)
                )
        for row in reversed(candidates):
            if not material(row):
                continue
            index = next(
                (i for i, r in enumerate(refs, 1) if r["url"] == row["url"]), None
            )
            if index is None:
                refs.append(row)
                index = len(refs)
            if index in picks:
                picks.remove(index)
            picks.insert(0, index)
        groups.append(
            dict(topic=topic, sources=[dict(number=i, **refs[i - 1]) for i in picks])
        )
    return groups


def resolve(decision, turn, refs):
    plan = decision.plan if decision.action in ("create", "revise") else None
    allowed = (
        {node.id for node in plan.nodes}
        if plan
        else (
            {turn.resource_node}
            if decision.action == "teach" and turn.resource_node
            else set()
        )
    )
    result = {}
    for item in decision.node_sources:
        check(
            item.node in allowed and item.node not in result,
            "请只给本次地图中的节点或指定资料节点绑定一次来源",
        )
        check(
            not item.focus or not re.search(r"https?://|www\.", item.focus, re.I),
            "focus 只写阅读任务",
        )
        selected = []
        for number in item.sources:
            check(number <= len(refs), "请使用本轮工具返回的来源编号")
            link = material(refs[number - 1], item.focus)
            check(
                link and all(link["url"] != x["url"] for x in selected),
                "请选择不同的 HTTPS 学习资料",
            )
            selected.append(link)
        result[item.node] = selected
    if plan:
        for node in plan.nodes:
            if not node.lesson:
                continue
            # Fill missing exact matches even when the model skipped the lookup.
            doc = next(
                manuals(plan.goal, node.title + " " + node.lesson.objective), None
            )
            if not doc:
                continue
            if node.id not in result:
                result[node.id] = [material(doc, doc["summary"])]
            elif re.search("官方|原站", turn.text):
                host = urlsplit(doc["url"]).hostname
                direct = [r for r in result[node.id] if r["host"] == host]
                result[node.id] = direct or [material(doc, doc["summary"])]
    if turn.resource_node and decision.action == "teach" and not result:
        choices = [link for r in refs if (link := material(r))]
        if choices:
            result[turn.resource_node] = choices[:2]
    return result


GUIDES = {
    "pitch": ("usability", "defense", "explain"),
    "uke": ("pulse", "coordination", "recording"),
    "paper": ("chart", "causal", "effect"),
    "lens": (
        (
            "观察主体背后的干扰",
            "https://lightroom.adobe.com/academy/principles/composition/background",
            "只改变拍摄位置，比较背景中最抢眼的物体。",
        ),
        (
            "用光线拍出纹理",
            "https://www.adobe.com/creativecloud/photography/type/texture-photography",
            "同一物体拍顺光和侧光两版，圈出阴影边界。",
        ),
        (
            "用组照讲故事 · PDF",
            "https://jea.org/wp-content/uploads/photojournalism/cjet-photo-story-original.pdf",
            "留下交代环境、展示动作和突出细节的三张照片。",
        ),
    ),
    "speak": (
        (
            "日常英语对话",
            "https://learnenglish.britishcouncil.org/free-resources/speaking/a1",
            "选一段日常对话，把自己的请求改成一句完整问句。",
        ),
        (
            "没听清时怎样确认",
            "https://learnenglish.britishcouncil.org/free-resources/speaking/a1/checking-understanding",
            "先听一遍，再试着复述对方说的时间。",
        ),
        "speaking",
    ),
    "data": ("csv", "rates", "chart"),
}


def starter_links(state):
    key = state.get("guide")
    if key not in GUIDES:
        return {}
    course = catalog.INDEX[key]
    original = course["plan"]
    if (
        state.get("edition") != course["version"]
        or original["goal"] != state["plan"]["goal"]
    ):
        return {}
    current = {n["id"]: n for n in state["plan"]["nodes"]}
    links = {}
    for n, source in zip(original["nodes"], GUIDES[key], strict=True):
        node = current.get(n["id"])
        if (
            not node
            or assessment_scope(node) != assessment_scope(n)
            or not all(i in links for i in n["requires"])
        ):
            break
        if isinstance(source, str):
            c = handbook.CARDS[source]
            title, url, focus = c.title, c.url, c.practice
        else:
            title, url, focus = source
        if entry := material(dict(title=title, url=url), focus):
            links[n["id"]] = entry
    return links


def view(state):
    """Only the current content scopes are visible, including to the agent."""
    library = state.get("_library", {})
    result = {
        node: list(library[scope])
        for node, scope in state.get("scopes", {}).items()
        if scope in library
    }
    for node, link in starter_links(state).items():
        rows = result.setdefault(node, [])
        if len(rows) < 6 and not any(r["url"] == link["url"] for r in rows):
            rows.append(link)
    return result


GUIDE = """
检索命中含“官方”的标题也可能是转载，按域名判断。明确要官方资料时，应优先选 match_resources 中的项目原站或作者文档，无法确认时不要称为官方。coaching_pass 已返回的工具结果直接复用。
为新地图或新增节点配资料时，按具体任务批量调用 match_resources，可与 web_search 串联。最终 JSON 顶层加 node_sources 数组，每项形如 {"node":"a","sources":[1],"focus":"找出第一个空拍，跟着拍一次"}。node 用最终地图的真实 id，每个节点最多一项，sources 只选本轮工具返回的 1 至 3 个不同的 HTTPS 来源编号，优先原始文档。focus 写一个具体阅读动作。尽量覆盖有资料的节点，尤其第一步。不相关或没有可靠来源就跳过，禁止自编网址。链接和摘要不能证明已读全文。只在 create、revise 或指定 resource_node 查资料时写 node_sources，其余时候省略。"""
