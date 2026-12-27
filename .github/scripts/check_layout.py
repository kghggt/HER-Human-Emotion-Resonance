"""Check first-party documentation and layout without importing Windows dependencies."""
import ast
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit

root = Path(__file__).resolve().parents[2]
errors = []
docs = [*root.glob("*.md"), *root.glob("docs/*.md"), root / "desktop/README.md"]
for doc in docs:
    content = doc.read_text(encoding="utf-8")
    urls = re.findall(r'\]\(([^)\s]+)\)|<img\s+src="([^"]+)"', content)
    for markdown, image in urls:
        url = urlsplit(markdown or image)
        if url.scheme or url.netloc or not url.path:
            continue
        target = (doc.parent / unquote(url.path)).resolve()
        if root not in target.parents or not target.exists():
            errors.append(f"{doc.relative_to(root)} links to missing file {url.path}")

for relative in [
    "desktop/assistant.py", "desktop/.env.example", "desktop/GPT-SoVITS/api_v2.py",
    "desktop/GPT-SoVITS/GPT_SoVITS/module/models_onnx.py",
    "desktop/live2d/companion/body.png", "desktop/live2d/companion/face.png",
    "desktop/memory.py", "desktop/pet_window.py",
    "desktop/requirements.txt", "desktop/start.bat", "desktop/start.ps1",
]:
    if not (root / relative).is_file():
        errors.append(f"Missing {relative}")

for source in (root / "desktop").glob("*.py"):
    ast.parse(source.read_text(encoding="utf-8-sig"), filename=str(source))

tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
for name in filter(None, tracked):
    if name.startswith("mobile/"):
        errors.append(f"Source from the other platform: {name}")
    f = Path(name)
    if f.name in {".env", "key.properties"} or f.suffix.lower() in {
        ".apk", ".aab", ".jks", ".keystore", ".ckpt", ".pth", ".safetensors"
    }:
        errors.append(f"Unexpected file in source tree: {name}")
if errors:
    raise SystemExit("\n".join(errors))
print(f"Checked {len(docs)} documentation files, Python syntax and source layout.")
