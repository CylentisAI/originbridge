"""Offline, bounded, one-shot reader. Invoked with -I from cepa.evidence_reader."""
import io
import json
import os
import re
import sys

LIMIT = 4 * 1024 * 1024


def limit_process():
    if os.name == "posix":
        import resource
        cap=1536*1024*1024
        resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
        resource.setrlimit(resource.RLIMIT_CPU,(24,28))


def plain(raw):
    from pathlib import Path
    from pypdf import PdfReader, overwrite_configuration
    # -I omits this repository. Load only the bundled, state-free parser
    # from beside this worker. No caller-supplied module path or cwd.
    sys.path.append(str(Path(__file__).resolve().parents[1] / "cepa"))
    from pdf_script import page_text
    overwrite_configuration(zlib_maximum_output_length=LIMIT,lzw_maximum_output_length=LIMIT,
                            run_length_maximum_output_length=LIMIT,ascii85_maximum_output_length=LIMIT,
                            array_based_stream_maximum_output_length=LIMIT,embedded_files_maximum_output_length=LIMIT)
    if (b"%%EOF" not in raw[-2048:] or
            re.search(rb"/(?:JavaScript|JS|EmbeddedFile|Launch|RichMedia|XFA|SubmitForm)\b", raw)):
        raise ValueError
    reader=PdfReader(io.BytesIO(raw))
    if reader.is_encrypted or not 1 <= len(reader.pages) <= 12:
        raise ValueError
    view = reader.root_object.get("/OpenAction")
    if view is not None and not (isinstance(view, list) and len(view)>=2 and
                                 str(view[1]) in {"/Fit","/FitH","/FitV","/FitB","/FitBH","/FitBV","/XYZ"}):
        raise ValueError
    if any(key in reader.root_object for key in ("/AA","/Collection")):
        raise ValueError
    if reader.attachment_list and next(iter(reader.attachment_list),None) is not None:
        raise ValueError
    result=[]
    for page in reader.pages:
        if "/AA" in page:
            raise ValueError
        content=page.get_contents()
        if content and len(content.get_data()) > LIMIT:
            raise ValueError
        result.append(page_text(page, limit=96_000))
        if sum(map(len,result))>96_000:
            raise ValueError
    return result


def images(raw,mode):
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS=16_000_000
    if mode=="scanned":
        import pymupdf as fitz
        with fitz.open(stream=raw,filetype="pdf") as doc:
            if doc.needs_pass or not 1<=len(doc)<=4:
                raise ValueError
            for page in doc:
                if not 20<=min(page.rect.width,page.rect.height)<=max(page.rect.width,page.rect.height)<=5000:
                    raise ValueError
                zoom=min(2.6,2200/max(page.rect.width,page.rect.height))
                pix=page.get_pixmap(matrix=fitz.Matrix(zoom,zoom),colorspace=fitz.csGRAY,annots=False)
                yield Image.frombytes("L",(pix.width,pix.height),pix.samples)
        return
    with Image.open(io.BytesIO(raw)) as img:
        if (img.format != {"png":"PNG","jpg":"JPEG","jpeg":"JPEG","webp":"WEBP"}.get(mode)
                or img.n_frames!=1 or img.width*img.height>16_000_000 or max(img.size)>8192 or min(img.size)<36):
            raise ValueError
        img.verify()
    with Image.open(io.BytesIO(raw)) as img:
        img.load()
        thumb = ImageOps.exif_transpose(img).convert("RGBA")
        thumb.thumbnail((2400,2400), Image.Resampling.LANCZOS)
        base = Image.new("RGB",thumb.size,"white")
        base.paste(thumb,mask=thumb.getchannel("A"))
        yield ImageOps.autocontrast(base.convert("L"))


def ocr(raw,mode):
    if os.environ.get("OB_MODULE"):
        sys.path.insert(0,os.environ["OB_MODULE"])
    from tesserocr import PyTessBaseAPI, PSM
    readings=[]
    with PyTessBaseAPI(path=os.environ["OB_DATA"], lang="eng+ara", psm=PSM.SINGLE_BLOCK) as engine:
        for im in images(raw,mode):
            engine.SetImage(im)
            text=engine.GetUTF8Text()
            if engine.MeanTextConf()<46:
                raise ValueError
            readings.append(text)
    return readings


if __name__=="__main__":
    try:
        limit_process()
        data=sys.stdin.buffer.read(LIMIT+1)
        if not 0<len(data)<=LIMIT:
            raise ValueError
        mode=sys.argv[1]
        output=plain(data) if mode=="pdf" else ocr(data,mode)
        sys.stdout.buffer.write(json.dumps(output,ensure_ascii=True).encode())
    except Exception:
        sys.exit(2)
