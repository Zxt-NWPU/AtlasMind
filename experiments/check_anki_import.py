"""Optional native Anki import smoke test, always creates its own temporary collection."""
from pathlib import Path
from tempfile import TemporaryDirectory

from anki.collection import Collection, ImportAnkiPackageRequest
from atlas import review_kit


def check():
    cards = [
        dict(front="最小输入是什么？", back="空列表"),
        dict(front="输入边界", back="中文 & <标签>"),
    ]
    with TemporaryDirectory() as temp:
        folder = Path(temp).resolve()
        path = folder / "review.apkg"
        col = Collection(str(folder / "collection.anki2"))
        try:
            for selected in (cards, cards[:1], cards):
                path.write_bytes(review_kit.package(selected, "example", "回归测试"))
                request = ImportAnkiPackageRequest(package_path=str(path))
                request.options.with_scheduling = False
                col.import_anki_package(request)
                assert col.card_count() == col.note_count() == 2
                fields = col.db.list("select flds from notes")
                assert any("最小输入" in value for value in fields)
                assert any("&lt;标签&gt;" in value for value in fields)
        finally:
            col.close()
    print("Anki import, partial reimport and full reimport passed")


if __name__ == "__main__":
    check()
