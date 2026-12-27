"""Prepare only explicitly attached material. No external URL retrieval."""

import base64
import json
import re
import wave
from html import escape
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path

from fastapi import HTTPException
from PIL import Image
from pypdf import PdfReader

from . import model, omni, practice_files
from .retrieval import select_passages


class Notebook(HTMLParser):
    # Reconstruct a small document language. All attributes and active tags disappear.
    allowed = set(
        "h1 h2 h3 h4 p b strong i em u pre code blockquote ul ol li table thead tbody tr th td details summary section article div span br hr small mark sub sup".split()
    )

    def __init__(self, compact_notes=True):
        super().__init__()
        self.chunks = []
        self.fold_notes = compact_notes
        self.notes = 0

    def handle_starttag(self, tag, attrs):
        if tag == "small" and self.fold_notes:
            if not self.notes:
                self.chunks.append("<details><summary>补充说明</summary>")
            self.notes += 1
            return
        if tag in self.allowed:
            self.chunks.append("<" + tag + ">")

    def handle_endtag(self, tag):
        if tag == "small" and self.fold_notes:
            if self.notes:
                self.notes -= 1
                if not self.notes:
                    self.chunks.append("</details>")
            return
        if tag in self.allowed:
            self.chunks.append("</" + tag + ">")

    def handle_data(self, data):
        self.chunks.append(escape(data))


def document(content, request=""):
    explicit = bool(
        re.search(
            r"(?:请|要|用|保留|允许|改成|设为|使用|采用|写成|放在|做成|显示)(?:用|以)?(?:小字|小号字|小字号|小一号的字)",
            request,
        )
    ) and not re.search("不要|别用|禁止|不用|不希望|避免|不能|取消|不允许", request)
    parser = Notebook(compact_notes=not explicit)
    parser.feed(content)
    parser.close()
    return (
        """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><meta name="viewport" content="width=device-width"><style>
    body{font:16px/1.8 system-ui;color:#192940;padding:10px 16px 60px;overflow-wrap:anywhere}h1{font-size:24px}h2{font-size:20px;color:#2053ad}details,pre,blockquote{padding:14px;border-radius:14px;background:#f1f6ff;margin:14px 0}summary{cursor:pointer;font-weight:600;color:#245abb}pre{white-space:pre-wrap}table{border-collapse:collapse}th,td{padding:5px;border:1px solid #cbd8ee}mark{background:#fff0b7}</style><body>"""
        + "".join(parser.chunks)
        + ("</details>" if parser.notes else "")
        + "</body></html>"
    )


def decode_text(buf):
    if buf.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = buf.decode("utf-16")
    else:
        try:
            text = buf.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = buf.decode("gb18030")
    if any(ord(c) < 32 and c not in "\n\r\t" for c in text):
        raise ValueError("文件不是纯文本")
    return text


def display_name(name):
    """Client names are labels, never paths or upstream identifiers."""
    return str(name).replace("\\", "/").rsplit("/", 1)[-1].strip() or "练习附件"


def practice_result(kind, report):
    """Project bounded local facts; never publish the document excerpt itself."""
    if not isinstance(report, dict) or kind not in {"recording", "meter", "bibliography"}:
        return None
    result = {"kind": kind}
    counters = {
        "recording": ("points", "longest_count", "longest_truncated"),
        "meter": ("checked", "skipped", "differences", "examples_total", "examples_truncated",
                  "skipped_examples_total", "skipped_examples_truncated"),
        "bibliography": ("count", "unresolved", "duplicate_occurrences", "missing_doi", "invalid_doi",
                         "duplicate_examples_total", "duplicate_examples_truncated",
                         "missing_examples_total", "missing_examples_truncated",
                         "invalid_examples_total", "invalid_examples_truncated"),
    }[kind]
    for key in counters:
        value = report.get(key)
        if type(value) is int and 0 <= value <= 1000000:
            result[key] = value
    for key in ("shortest_ms", "longest_ms") if kind == "recording" else ():
        value = report.get(key)
        if isinstance(value, str) and re.fullmatch(r"\d{1,16}(?:\.\d{1,16})?", value):
            result[key] = value
    groups = {
        "recording": {"longest_pairs": ("from_point", "to_point")},
        "meter": {"examples": ("part", "bar_index"), "skipped_examples": ("part", "bar_index")},
        "bibliography": {"duplicate_examples": ("first_index", "duplicate_index"),
                         "missing_examples": ("index",), "invalid_examples": ("index",)},
    }[kind]
    for key, positions in groups.items():
        rows = report.get(key)
        if not isinstance(rows, list):
            continue
        result[key] = []
        for row in rows[:8]:
            if not isinstance(row, dict) or not all(
                type(row.get(p)) is int and 1 <= row[p] <= 1000000 for p in positions
            ):
                continue
            item = {p: row[p] for p in positions}
            if kind == "meter" and key == "examples":
                for number in ("expected", "observed"):
                    value = row.get(number)
                    if isinstance(value, str) and re.fullmatch(r"\d{1,16}(?:/\d{1,16})?", value):
                        item[number] = value
            elif kind == "meter" and key == "skipped_examples":
                reason = row.get("reason")
                allowed = {"弱起小节，按不完整小节跳过", "时值单位格式无法判定", "拍号信息不足，无法核对",
                           "复合拍号格式无法判定", "拍号格式无法判定", "小节内拍号变化，无法判定",
                           "缺少拍号时值，无法判定", "时值格式无法判定", "时值顺序无法判定",
                           "没有可核对的时值", "小节无法完整核对"}
                if reason in allowed:
                    item["reason"] = reason
            result[key].append(item)
    if kind == "recording" and isinstance(report.get("longest_after"), list):
        result["longest_after"] = [v for v in report["longest_after"][:8]
                                   if type(v) is int and 1 <= v <= 1000000]
    result["note"] = {
        "recording": "仅统计标签时间戳，不推断声音或演奏表现。点号从一开始。",
        "meter": "仅核对小节时值；弱起或无法判定的小节跳过，不判断音高或演奏。位置从一开始。",
        "bibliography": "仅核对导出题录和 DOI，不自动合并或删除。缺 DOI 不代表文献无效。位置从一开始。",
    }[kind]
    return result


def public_info(info):
    """Keep existing attachment metadata while excluding raw material and paths."""
    if not isinstance(info, dict):
        return info
    public = {k: v for k, v in info.items() if k not in ("image", "excerpt", "practice_result")}
    if "name" in public:
        public["name"] = display_name(public["name"])
    if isinstance(info.get("attachments"), list):
        public["attachments"] = [public_info(x) for x in info["attachments"]]
    if report := practice_result(info.get("practice_tool"), info.get("practice_result")):
        public["practice_result"] = report
    return public


def inspect(f):
    try:
        buf = base64.b64decode(f.data, validate=True)
        if not 0 < len(buf) <= 8 * 1024 * 1024:
            raise ValueError
        # Preserve a useful display name without sending a client-side file path upstream.
        info = {"name": display_name(f.name)}
        suffix = Path(f.name).suffix.lower()
        if suffix in (".jpg", ".jpeg", ".png", ".webp"):
            if "image" not in model.config()["inputs"]:
                raise HTTPException(422, "此模型未启用图片")
            with Image.open(BytesIO(buf)) as img:
                if img.width * img.height > 16000000 or img.format not in (
                    "JPEG",
                    "PNG",
                    "WEBP",
                ):
                    raise ValueError
                info["mime"] = Image.MIME[img.format]
                img.verify()
            info["image"] = "data:" + info["mime"] + ";base64," + f.data
        elif suffix in (".musicxml", ".json"):
            score = suffix == ".musicxml"
            try:
                text = decode_text(buf)
                report = (
                    practice_files.score_report(text)
                    if score
                    else practice_files.bibliography(text)
                )
            except (ValueError, RecursionError):
                raise HTTPException(
                    422,
                    "请使用未压缩的分谱 MusicXML 文件"
                    if score
                    else "请从 Zotero 导出 CSL JSON 题录列表",
                ) from None
            info.update(
                mime="application/vnd.recordare.musicxml+xml"
                if score
                else "application/json",
                practice_tool="meter" if score else "bibliography",
                excerpt=json.dumps(report, ensure_ascii=False),
                practice_result=practice_result("meter" if score else "bibliography", report),
            )
        elif suffix in (".txt", ".md", ".csv", ".pdf"):
            if suffix == ".pdf":
                reader = PdfReader(BytesIO(buf))
                if len(reader.pages) > 25:
                    raise HTTPException(422, "请截取 25 页以内的材料")
                text = "\n".join(page.extract_text() for page in reader.pages)
            else:
                text = decode_text(buf)
            if text.count("\ufffd") > max(3, len(text) // 50):
                raise HTTPException(422, "文字无法正确解码，请另存为 UTF-8 或上传截图")
            if not text.strip() or len(text) > 120000:
                raise HTTPException(
                    422, "请提交含文字的材料，最多 12 万字。扫描件可拍照上传。"
                )
            info.update(
                mime="application/pdf" if suffix == ".pdf" else "text/plain",
                excerpt=text,
            )
        elif suffix in (".mp3", ".mp4"):
            video = suffix == ".mp4"
            if video and (len(buf) < 16 or buf[4:8] != b"ftyp" or b"mdat" not in buf):
                raise ValueError
            if not video and not (
                buf.startswith(b"ID3")
                or len(buf) > 2
                and buf[0] == 255
                and buf[1] & 224 == 224
            ):
                raise ValueError
            info.update(mime="video/mp4" if video else "audio/mpeg")
        elif suffix == ".wav":
            with wave.open(BytesIO(buf)) as fobj:
                if (
                    fobj.getframerate()
                    not in (8000, 16000, 22050, 24000, 32000, 44100, 48000)
                    or fobj.getsampwidth() != 2
                    or fobj.getnchannels() > 2
                ):
                    raise ValueError
                pcm = fobj.readframes(120 * fobj.getframerate() + 1)
                if (
                    not pcm
                    or len(pcm) > 120 * fobj.getframerate() * 2 * fobj.getnchannels()
                ):
                    raise ValueError
                stream = BytesIO()
                with wave.open(stream, "wb") as writer:
                    writer.setparams(fobj.getparams())
                    writer.setnframes(0)
                    writer.writeframes(pcm)
                buf = stream.getvalue()
            info.update(mime="audio/wav")
        else:
            raise ValueError
        info["size"] = len(buf)
        return info, buf
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "无法读取材料，请检查格式和大小") from None


def prepare(t):
    # Complete all local checks before sending any bytes to an external service.
    batch, errors = [], []
    labels = "audacity" in t.text.lower() or "点标签" in t.text
    for index, upload in enumerate(t.uploads, 1):
        suffix = Path(upload.name).suffix.lower()
        code = {".musicxml": "invalid_musicxml", ".json": "invalid_bibliography"}.get(suffix, "unreadable_file")
        try:
            info, raw = inspect(upload)
            if labels and info["name"].lower().endswith(".txt"):
                code = "invalid_label"
                try:
                    report = practice_files.label_report(info["excerpt"])
                except ValueError as e:
                    raise HTTPException(422, str(e)) from None
                info.update(
                    practice_tool="recording",
                    excerpt=json.dumps(report, ensure_ascii=False),
                    practice_result=practice_result("recording", report),
                )
            batch.append((info, raw))
        except HTTPException as exc:
            if exc.status_code != 422:
                raise
            errors.append(dict(index=index, name=display_name(upload.name), code=code,
                               message=str(exc.detail)))
    if errors:
        raise HTTPException(422, dict(message="部分文件无法读取", file_errors=errors))
    if sum(len(raw) for _, raw in batch) > 16 * 1024 * 1024:
        raise HTTPException(422, "附件合计请控制在 16 MB 以内")
    documents = [info for info, _ in batch if "excerpt" in info]
    for doc in documents:
        budget = 24000 // len(documents)
        if len(doc["excerpt"]) > budget:
            model.activity.get()("正在定位相关段落")
            doc["sampled"] = True
            doc["excerpt"] = select_passages(doc["excerpt"], t.text, budget)
    formats = {"audio/wav": "wav", "audio/mpeg": "mp3", "video/mp4": "mp4"}
    recordings = [(index, info, buf) for index, (info, buf) in enumerate(batch, 1)
                  if info["mime"] in formats]
    if len(recordings) > 1:
        raise HTTPException(422, "一次可发送一段录音或视频")
    if recordings:
        index, info, buf = recordings[0]
        fmt = formats[info["mime"]]
        try:
            if fmt != "wav" or omni.workspace():
                model.activity.get()("正在观看视频" if fmt == "mp4" else "正在听录音")
                info["observations"] = omni.observe(buf, fmt, t.text)
            else:
                model.activity.get()("正在转写语音")
                with model.client() as c:
                    res = c.post(
                        "/v1/tools/asr", files={"file": ("voice.wav", buf, "audio/wav")}
                    )
                    res.raise_for_status()
                    transcript = res.json()["text"]
                    if not isinstance(transcript, str) or not transcript.strip():
                        raise HTTPException(422, "没听清语音，请重录或输入文字")
                    info["transcript"] = transcript
        except HTTPException as exc:
            message = str(exc.detail) if isinstance(exc.detail, str) else "音视频处理失败，请稍后重试"
            code = "unreadable_recording" if exc.status_code == 422 else "recording_service_unavailable"
            raise HTTPException(exc.status_code, dict(message=message, file_errors=[
                dict(index=index, name=display_name(info["name"]), code=code, message=message)
            ])) from None
        except Exception:
            message = "语音转写失败，请稍后重试"
            raise HTTPException(502, dict(message=message, file_errors=[
                dict(index=index, name=display_name(info["name"]),
                     code="recording_service_unavailable", message=message)
            ])) from None
    return batch


def speech(text, avatar):
    with model.client() as c:
        res = c.post(
            "/v1/tools/tts",
            json={
                "text": text,
                "voice_id": "tide" if avatar in (1, 3) else "stella",
                "format": "wav",
            },
        )
        res.raise_for_status()
        return res.content
