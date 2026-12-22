"""Prepare only explicitly attached material. No external URL retrieval."""

import base64
from html import escape
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
import wave
from PIL import Image
from pypdf import PdfReader
from fastapi import HTTPException
from . import model


class Notebook(HTMLParser):
    # Reconstruct a small document language. All attributes and active tags disappear.
    allowed = set(
        "h1 h2 h3 h4 p b strong i em u pre code blockquote ul ol li table thead tbody tr th td details summary section article div span br hr small mark sub sup".split()
    )

    def __init__(self):
        super().__init__()
        self.chunks = []

    def handle_starttag(self, tag, attrs):
        if tag in self.allowed:
            self.chunks.append("<" + tag + ">")

    def handle_endtag(self, tag):
        if tag in self.allowed:
            self.chunks.append("</" + tag + ">")

    def handle_data(self, data):
        self.chunks.append(escape(data))


def document(content):
    parser = Notebook()
    parser.feed(content)
    parser.close()
    return (
        """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><meta name="viewport" content="width=device-width"><style>
    body{font:16px/1.8 system-ui;color:#192940;padding:10px 16px 60px;overflow-wrap:anywhere}h1{font-size:24px}h2{font-size:20px;color:#2053ad}details,pre,blockquote{padding:14px;border-radius:14px;background:#f1f6ff;margin:14px 0}summary{cursor:pointer;font-weight:600;color:#245abb}pre{white-space:pre-wrap}table{border-collapse:collapse}th,td{padding:5px;border:1px solid #cbd8ee}mark{background:#fff0b7}</style><body>"""
        + "".join(parser.chunks)
        + "</body></html>"
    )


def inspect(t):
    if not t.file:
        return None, None
    f = t.file
    try:
        buf = base64.b64decode(f.data, validate=True)
        if not 0 < len(buf) <= 8 * 1024 * 1024:
            raise ValueError
        info = {"name": f.name}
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
        elif suffix in (".txt", ".md", ".csv", ".pdf"):
            if suffix == ".pdf":
                reader = PdfReader(BytesIO(buf))
                if len(reader.pages) > 25:
                    raise HTTPException(422, "请截取 25 页以内的材料")
                text = "\n".join(page.extract_text() for page in reader.pages)
            else:
                text = buf.decode("utf-8-sig")
            if not text.strip() or len(text) > 24000:
                raise HTTPException(
                    422, "请提交含文字的材料，最多 24000 字。扫描件可拍照上传。"
                )
            info.update(
                mime="application/pdf" if suffix == ".pdf" else "text/plain",
                excerpt=text,
            )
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
            with model.client() as c:
                res = c.post(
                    "/v1/tools/asr", files={"file": ("voice.wav", buf, "audio/wav")}
                )
                res.raise_for_status()
                transcript = res.json()["text"]
                if not transcript.strip():
                    raise HTTPException(422, "没听清语音，请重录或输入文字")
                info.update(mime="audio/wav", transcript=transcript)
        else:
            raise ValueError
        return info, buf
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "材料无法读取或语音未能转写，请检查格式和大小")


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
