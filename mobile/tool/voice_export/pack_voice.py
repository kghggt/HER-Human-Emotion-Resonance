from importlib.metadata import distribution
from pathlib import Path
import hashlib, os, zipfile

folder = Path('model')
files = {
    'NOTICE.txt', 'context.onnx', 'semantic.onnx', 'vocoder.onnx', 'phones.tsv',
    'prompt.bin', 'reference.bin', 'reference.ids'
}
text = """HER Voice v1 – Android Mandarin offline inference
Original model: kghggt/HER-Human-Emotion-Resonance v2.0
Converted from Her-e15.ckpt, Her_e8_s880.pth and flag.wav, with frozen HuBERT prompt
and speaker conditioning, quantized semantic decoder and Chinese context model.
Original voice data remains under the original owner's rights.

GPT-SoVITS (RVC-Boss), MIT
https://github.com/RVC-Boss/GPT-SoVITS
""" + Path(os.environ['GSV'] + '/../LICENSE').read_text() + """
Pinyin mappings generated using pypinyin 0.51, MIT
https://github.com/mozillazg/python-pinyin
""" + distribution('pypinyin').read_text('LICENSE.txt') + """
Chinese RoBERTa-wwm-ext-large (HFL). The context model uses a quantized,
truncated variant with projected output, adapted for offline synthesis.
https://huggingface.co/hfl/chinese-roberta-wwm-ext-large
""" + Path('/usr/share/common-licenses/Apache-2.0').read_text()
(folder / 'NOTICE.txt').write_text(text, encoding='utf-8')
target = Path('pack/HER-Voice-v1.zip')
target.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED, compresslevel=5) as z:
    for name in sorted(files):
        f = folder / name
        print(f.name, f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest(), flush=True)
        z.write(f, f.name)
with zipfile.ZipFile(target) as z:
    assert not z.testzip()
print(target, target.stat().st_size, hashlib.sha256(target.read_bytes()).hexdigest())
