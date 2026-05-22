import asyncio
import json
import os
import subprocess
import uuid
from concurrent.futures import ThreadPoolExecutor

_pool = ThreadPoolExecutor(max_workers=4)

OUTPUT_BASE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "magic_pdf_output"
)


def _try_api(file_path: str, output_dir: str) -> str:
    try:
        from magic_pdf.data.dataset import PymuDocDataset
        from magic_pdf.data.data_reader_writer import FileBasedDataWriter
        from magic_pdf.config.enums import SupportedPdfParseMethod
    except ImportError:
        raise RuntimeError("API not available")

    with open(file_path, "rb") as fh:
        pdf_bytes = fh.read()

    writer = FileBasedDataWriter(output_dir)
    ds = PymuDocDataset(pdf_bytes)

    method = SupportedPdfParseMethod.OCR

    for mname in ("pipe", "apply", "process", "parse"):
        try:
            fn = getattr(ds, mname, None)
            if fn is None:
                continue
            fn(method=method, imageWriter=writer, textWriter=writer)
            result = _collect_text(output_dir)
            if result:
                return result
        except TypeError:
            try:
                fn(writer=writer, method=method)
                result = _collect_text(output_dir)
                if result:
                    return result
            except Exception:
                continue
        except Exception:
            continue

    raise RuntimeError("API failed")


def _collect_text(output_dir: str) -> str:
    for root, dirs, files in os.walk(output_dir):
        for f in sorted(files):
            full = os.path.join(root, f)
            if f.endswith(".md"):
                with open(full, "r", encoding="utf-8") as fh:
                    t = fh.read()
                if t and t.strip():
                    return t
            if f.endswith(".json") and "middle" not in f.lower():
                try:
                    with open(full, "r", encoding="utf-8") as fh:
                        data = json.load(fh)
                    content = data.get("content", "") or data.get("text", "")
                    if isinstance(content, list):
                        content = "\n".join(
                            str(c.get("text", ""))
                            for c in content
                            if isinstance(c, dict)
                        )
                    if content and content.strip():
                        return content
                except Exception:
                    pass
            if f.endswith(".txt") or f.endswith(".text"):
                with open(full, "r", encoding="utf-8") as fh:
                    t = fh.read()
                if t and t.strip():
                    return t
    return ""


def _try_pymupdf_fallback(file_path: str) -> str:
    try:
        import fitz
    except ImportError:
        return ""
    doc = fitz.open(file_path)
    texts = []
    for page in doc:
        t = page.get_text()
        if t and t.strip():
            texts.append(t)
    doc.close()
    return "\n".join(texts)


def extract_text(file_path: str) -> str:
    run_id = uuid.uuid4().hex[:8]
    out_dir = os.path.join(OUTPUT_BASE, run_id)
    os.makedirs(out_dir, exist_ok=True)

    last_result = None
    last_method = None

    try:
        text = _try_api(file_path, out_dir)
        if text and text.strip():
            return text
    except RuntimeError:
        pass

    for method in ("txt", "auto", "ocr"):
        cargs = ["magic-pdf", "-p", file_path, "-o", out_dir, "-m", method]
        try:
            last_method = method
            last_result = subprocess.run(
                cargs, capture_output=True, text=True, timeout=600,
            )
            text = _collect_text(out_dir)
            if text and text.strip():
                return text
        except Exception:
            continue

    fallback = _try_pymupdf_fallback(file_path)
    if fallback and fallback.strip():
        return fallback

    extra = ""
    if last_result:
        extra = (
            f"\nmethod: {last_method}"
            f"\nstdout: {last_result.stdout[-500:]}"
            f"\nstderr: {last_result.stderr[-500:]}"
        )
    raise RuntimeError(
        f"MinerU 和 PyMuPDF 均解析失败。output_dir: {out_dir}{extra}"
    )


async def extract_text_async(file_path: str) -> str:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_pool, extract_text, file_path)
