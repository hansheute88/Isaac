"""Re-run against the four original files, supplied separately."""
import sys
import json
from pathlib import Path
from watch import inspect

root = Path(sys.argv[1])
expected = json.loads(Path(__file__).with_name('result.json').read_text())
for name, ref in zip(['IMG_3262.webp','IMG_3263.png','IMG_3264.png','IMG_3265.png'], expected):
    if inspect(root / name) != ref:
        raise SystemExit('Abweichung: ' + name)
    print('OK',name)
