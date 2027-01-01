"""Verify or fetch the pinned public files for the offline API reader and presenter.

Run with --fetch to rebuild the bundled files from the official npm packages.
Only the listed byte streams are copied. No npm scripts or package code run.
"""
import base64
import hashlib
import io
from pathlib import Path
import sys
import tarfile
import urllib.request


STATIC=Path(__file__).resolve().parents[1]/'cepa'/'static'
SOURCES={
"swagger-ui-dist":("5.36.0","Lt6/Kb0gXmLdiabLhvso4VdJP9V7qJWB0zh0gzeXUV3+CMOTzMmvpJRSXN7EAjfwixwmoi9ezDbLHiexC7lA9A=="),
"@fontsource-variable/outfit":("6.0.0","hwzsy4fgMO65Rmb3brRQT2LE3EhrgPX7iK+gHWy/hoqcOCPSWXjHmKgtbR0Of690AaCdJ8p0WN6NxHqRHr1T9A=="),
"@fontsource-variable/jetbrains-mono":("6.0.1","pEUszzkFWBr/FrxImOcZTdfCiTFD1iZZzgQUfz78UpTJdCBpvJvixxseHjzBzlwPRW31JtKlJ8xT7jCurnUqOg==")
}
SWAGGER=('LICENSE','NOTICE','swagger-ui.css','swagger-ui-bundle.js','swagger-ui-bundle.js.LICENSE.txt')


def download(cache=None):
    for key,(version,sha) in SOURCES.items():
        last=key.split('/')[-1]
        filename=f"{last}-{version}.tgz"
        url=f"https://registry.npmjs.org/{key}/-/{filename}"
        raw=(cache/filename).read_bytes() if cache else urllib.request.urlopen(url,timeout=30).read()
        if hashlib.sha512(raw).digest()!=base64.b64decode(sha):
            raise RuntimeError("Review source integrity for "+key)
        path=STATIC/'vendor'/last
        path.mkdir(exist_ok=True,parents=True)
        with tarfile.open(fileobj=io.BytesIO(raw),mode="r:gz") as package:
            for file in SWAGGER if last=="swagger-ui-dist" else ("LICENSE","files/"+last+"-latin-wght-normal.woff2"):
                entry=package.getmember('package/'+file)
                if not entry.isfile() or entry.size>3000000:
                    raise RuntimeError("Unexpected asset "+file)
                data=package.extractfile(entry).read()
                (path/Path(file).name).write_bytes(data)
                print(last, Path(file).name, hashlib.sha256(data).hexdigest())


if __name__=="__main__":
    if sys.argv[1:]!=["--fetch"]:
        raise SystemExit("Usage: python tools/local_assets.py --fetch")
    download()
