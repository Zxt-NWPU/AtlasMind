# #26 文件证据快照

以下都是小型合成材料，不含用户附件或个人信息。每类文件提供一个输入样例和同一解析器输入在基线 `3097b79` 与本轮代码下的报告：

- [MusicXML 输入](musicxml.input.xml)、[旧报告](musicxml.before.json)、[新报告](musicxml.after.json)
- [Audacity 标签输入](audacity.input.txt)、[旧报告](audacity.before.json)、[新报告](audacity.after.json)
- [Zotero CSL JSON 输入](zotero.input.json)、[旧报告](zotero.before.json)、[新报告](zotero.after.json)

旧报告依据基线 `practice_files.py` 的字段和计算逻辑对同一合成输入复算；新报告由当前 `practice_files` 解析器实际生成。`tests/test_file_evidence.py` 覆盖位置、数量、截断、无泄漏和失败隔离。
