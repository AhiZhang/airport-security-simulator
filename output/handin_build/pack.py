"""Zip the hand-in folder with the project. An unfinished report gets a different file name."""

import re
import zipfile
from pathlib import Path

HAND, BUILD = Path("提交材料"), Path("output/build")
FILES = [
    HAND / "秋季大作业PPT.pptx",
    BUILD / "秋季大作业报告.docx",  # same text as the original, with the contents page updated
    BUILD / "秋季大作业报告.pdf",
    HAND / "运行说明.txt",
]
docx, pdf = FILES[1:3]
assert pdf.stat().st_mtime >= docx.stat().st_mtime, "PDF 比 Word 旧，请重新导出"

todo = 0
for path in FILES[:2]:
    with zipfile.ZipFile(path) as f:
        for name in f.namelist():
            if re.fullmatch(r"word/document\.xml|ppt/slides/slide\d+\.xml", name):
                text = re.sub("<[^>]+>", "", f.read(name).decode("utf-8"))
                todo += text.count("待填写")

project = [Path("README.md"), Path("pyproject.toml"), *Path(".").glob("题目4_*.*")]
for d in ("bagsim", "tests", "scripts", "docs", "examples", "results"):
    project += [p for p in sorted(Path(d).rglob("*")) if p.suffix in (".py", ".csv", ".md", ".png")]

done, draft = Path("秋季大作业.zip"), Path("秋季大作业_待填写.zip")
for old in (done, draft):
    old.unlink(missing_ok=True)
target = draft if todo else done
with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
    for path in FILES:
        z.write(path, path.name)
    for path in project:
        z.write(path, "BagSim/" + path.as_posix())
print(f"{target}，{len(FILES) + len(project)} 个文件")
if todo:
    print(f"还有 {todo} 处“待填写”，填完后重新运行")
