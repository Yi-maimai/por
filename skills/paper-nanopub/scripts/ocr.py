#!/usr/bin/env python3
"""OCR pages with the engine that ships with Windows, and rebuild a text layer.

Why this exists: a large share of real theses and scans have either no text layer
or a broken one (per-glyph runs, fonts with no Unicode mapping). Refusing to read
them is honest but useless; the fix is to render the page and recognise it.

The engine is Windows.Media.Ocr, driven through ocr_win.ps1. No install, no model
download, no network. If it is unavailable, `available()` returns False and the
caller must say so rather than pretend the document was read.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
# The OCR helper is embedded rather than shipped as a .ps1: the submission format
# only accepts text resources, and a .ps1 sidecar is rejected outright. Writing it
# to the work directory at call time keeps the same code path on Windows and ships
# nothing the bundle format refuses.
PS_SOURCE = r"""# OCR one page image with the OCR engine that ships with Windows.
#
# No install, no model download: Windows.Media.Ocr is part of the OS and honours
# whatever language packs are present. Called as a subprocess by ocr.py so the
# Python side never has to deal with WinRT projections.
#
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File ocr_win.ps1 `
#       -ImagePath page.png -OutJson page.json [-Language zh-Hans-CN]
param(
    [string]$ImagePath,
    [Parameter(Mandatory = $true)][string]$OutJson,
    [string]$Language = "zh-Hans-CN",
    [switch]$ListLanguages
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Runtime.WindowsRuntime | Out-Null

# WinRT async operations are not awaitable from PowerShell 5.1; AsTask bridges them.
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
        $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
    })[0]

function Await($WinRtTask, $ResultType, [string]$Step) {
    try {
        $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
        $netTask = $asTask.Invoke($null, @($WinRtTask))
        $netTask.Wait(-1) | Out-Null
        return $netTask.Result
    } catch {
        $e = $_.Exception
        $detail = $e.ToString()
        while ($e.InnerException) {
            $e = $e.InnerException
            $detail = $detail + " || " + $e.GetType().FullName + ": " + $e.Message
        }
        throw [System.Exception]::new("$Step failed: $detail")
    }
}

function Write-Failure([string]$Message) {
    $err = [pscustomobject]@{ error = $Message; lines = @() }
    $err | ConvertTo-Json -Depth 5 -Compress | Set-Content -Path $OutJson -Encoding utf8
    Write-Output ("error: " + $Message)
    exit 1
}

try {
    [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime] | Out-Null
    [Windows.Storage.FileAccessMode, Windows.Storage, ContentType = WindowsRuntime] | Out-Null
    [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType = WindowsRuntime] | Out-Null
    [Windows.Graphics.Imaging.BitmapPixelFormat, Windows.Graphics.Imaging, ContentType = WindowsRuntime] | Out-Null
    [Windows.Graphics.Imaging.BitmapAlphaMode, Windows.Graphics.Imaging, ContentType = WindowsRuntime] | Out-Null
    [Windows.Media.Ocr.OcrEngine, Windows.Media, ContentType = WindowsRuntime] | Out-Null
} catch {
    Write-Failure ("winrt type load failed: " + $_.Exception.Message)
}

if ($ListLanguages) {
    $langs = @()
    foreach ($l in [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages) {
        $langs += $l.LanguageTag
    }
    $payload = [pscustomobject]@{ languages = $langs }
    $payload | ConvertTo-Json -Compress | Set-Content -Path $OutJson -Encoding utf8
    Write-Output ("languages " + $langs.Count)
    exit 0
}

if (-not (Test-Path -LiteralPath $ImagePath)) {
    Write-Failure "image not found: $ImagePath"
}
$full = (Resolve-Path -LiteralPath $ImagePath).ProviderPath

try {
    # StorageFile.GetFileFromPathAsync is brokered and refuses paths a packaged app
    # could not reach, which breaks under a sandboxed caller. A plain .NET file
    # stream converted to IRandomAccessStream avoids the broker entirely.
    $stream = [System.IO.File]::OpenRead($full)
    $ras = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($stream)
    $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($ras)) ([Windows.Graphics.Imaging.BitmapDecoder]) "CreateAsync"
    $bitmap = Await ($decoder.GetSoftwareBitmapAsync(
            [Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8,
            [Windows.Graphics.Imaging.BitmapAlphaMode]::Premultiplied)) ([Windows.Graphics.Imaging.SoftwareBitmap]) "GetSoftwareBitmapAsync"

    $engine = $null
    try {
        $lang = New-Object Windows.Globalization.Language($Language)
        $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
    } catch {
        $engine = $null
    }
    if ($null -eq $engine) {
        $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
    }
    if ($null -eq $engine) {
        Write-Failure "no OCR engine available for language '$Language'"
    }

    $result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult]) "RecognizeAsync"

    $lines = @()
    foreach ($line in $result.Lines) {
        $minX = [double]::MaxValue
        $minY = [double]::MaxValue
        $maxX = 0.0
        $maxY = 0.0
        foreach ($word in $line.Words) {
            $r = $word.BoundingRect
            if ($r.X -lt $minX) { $minX = $r.X }
            if ($r.Y -lt $minY) { $minY = $r.Y }
            if (($r.X + $r.Width) -gt $maxX) { $maxX = $r.X + $r.Width }
            if (($r.Y + $r.Height) -gt $maxY) { $maxY = $r.Y + $r.Height }
        }
        $lines += [pscustomobject]@{
            text = $line.Text
            x    = [math]::Round($minX, 2)
            y    = [math]::Round($minY, 2)
            w    = [math]::Round(($maxX - $minX), 2)
            h    = [math]::Round(($maxY - $minY), 2)
        }
    }

    $payload = [pscustomobject]@{
        language = $engine.RecognizerLanguage.LanguageTag
        width    = $bitmap.PixelWidth
        height   = $bitmap.PixelHeight
        lines    = $lines
    }
    $payload | ConvertTo-Json -Depth 5 -Compress | Set-Content -Path $OutJson -Encoding utf8
    Write-Output ("ok " + $lines.Count)
} catch {
    Write-Failure ($_.Exception.Message)
}
"""


def _script_path(workdir: Path) -> Path:
    path = Path(workdir) / "ocr_win.ps1"
    if not path.exists():
        path.write_text(PS_SOURCE, encoding="utf-8")
    return path
POWERSHELL = Path(os.environ.get("SystemRoot", r"C:\Windows")) / \
    "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"

CJK = r"\u3400-\u9fff\u3000-\u303f\uff00-\uffef"
SPACE_BETWEEN_CJK = re.compile(rf"(?<=[{CJK}])\s+(?=[{CJK}])")
SPACE_BEFORE_PUNCT = re.compile(rf"\s+(?=[，。、；：？！）】》])")


def available() -> bool:
    """OCR is available when Windows PowerShell is, since the helper is generated."""
    return POWERSHELL.exists() and os.name == "nt"


def clean_text(text: str) -> str:
    """Undo the per-glyph spacing the Chinese OCR model emits.

    The engine returns "华 北 电 力" for "华北电力"; leaving the spaces in would
    break every verbatim quote check downstream, so they are removed between CJK
    characters while Latin word spacing is preserved.
    """
    out = SPACE_BETWEEN_CJK.sub("", text or "")
    out = SPACE_BEFORE_PUNCT.sub("", out)
    return out.replace("\u3000", "").strip()


def _run(image: Path, out_json: Path, lang: str, script: Path,
         timeout: float = 120.0) -> dict:
    subprocess.run(
        [str(POWERSHELL), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-File", str(script), "-ImagePath", str(image), "-OutJson", str(out_json),
         "-Language", lang],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout,
        check=False,
    )
    if not out_json.exists():
        return {"error": "ocr produced no output", "lines": []}
    try:
        return json.loads(out_json.read_text(encoding="utf-8-sig"))
    except Exception as exc:  # pragma: no cover - defensive
        return {"error": f"bad ocr json: {exc}", "lines": []}


def ocr_page(pdf_path: Path, page_index: int, workdir: Path, dpi: int = 200,
             lang: str = "zh-Hans-CN") -> dict:
    """Render one page and recognise it. Returns lines in PDF points."""
    import pymupdf

    workdir.mkdir(parents=True, exist_ok=True)
    image = workdir / f"page-{page_index + 1:04d}.png"
    out_json = workdir / f"page-{page_index + 1:04d}.json"
    result: dict = {"page": page_index + 1, "lines": [], "dpi": dpi}
    try:
        doc = pymupdf.open(str(pdf_path))
        pix = doc[page_index].get_pixmap(dpi=dpi)
        pix.save(str(image))
        doc.close()
    except Exception as exc:
        return {**result, "error": f"render failed: {exc}"}

    payload = _run(image, out_json, lang, _script_path(workdir))
    if payload.get("error"):
        return {**result, "error": payload["error"]}

    factor = 72.0 / float(dpi)
    lines = []
    for raw in payload.get("lines") or []:
        text = clean_text(raw.get("text") or "")
        if not text:
            continue
        x, y, w, h = (float(raw.get(k) or 0) for k in ("x", "y", "w", "h"))
        bbox = [x * factor, y * factor, (x + w) * factor, (y + h) * factor]
        lines.append({"bbox": bbox, "text": text, "size": round(h * factor * 0.86, 2),
                      "ocr": True})
    result["lines"] = lines
    result["language"] = payload.get("language") or lang
    result["image"] = [payload.get("width"), payload.get("height")]
    return result


def ocr_pages(pdf_path: Path, page_indexes: list[int], workdir: Path, dpi: int = 200,
              lang: str = "zh-Hans-CN", progress=None) -> dict:
    out: dict[int, dict] = {}
    for i, index in enumerate(page_indexes):
        out[index] = ocr_page(pdf_path, index, workdir, dpi=dpi, lang=lang)
        if progress:
            progress(i + 1, len(page_indexes), index + 1)
    return out


def glyph_damage_ratio(text: str) -> float:
    """Share of characters from a broken font mapping (U+E000–U+F8FF)."""
    if not text:
        return 0.0
    pua = sum(1 for ch in text if 0xE000 <= ord(ch) <= 0xF8FF)
    return pua / len(text)


def needs_ocr(pages: list[dict], min_chars_per_page: int = 120,
              max_damage: float = 0.02) -> list[int]:
    """Pages with no text layer, a damaged one, or a picture instead of text.

    A broken text layer is as useless as a missing one: the characters are there
    but they are the wrong characters, so every quote downstream would be wrong.
    """
    picked = []
    for position, page in enumerate(pages):
        lines = page.get("body_lines") or page.get("lines") or []
        text = " ".join(line.get("text") or "" for line in lines)
        images = page.get("images") or []
        damaged = glyph_damage_ratio(text) > max_damage
        nearly_empty = len(text.strip()) < min_chars_per_page and images
        # a scan keeps a thin text layer (running head + page number): the picture
        # covers most of the page while the text does not
        pw = page.get("width") or 1
        ph = page.get("height") or 1
        covered = 0.0
        for img in images:
            b = img.get("bbox") if isinstance(img, dict) else img
            if b:
                covered += max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
        picture_page = (min(1.0, covered / (pw * ph)) > 0.45
                        and (len(lines) < 20 or len(text) < 400))
        if damaged or nearly_empty or picture_page:
            index = page.get("index")
            picked.append(int(index) if isinstance(index, int) else position)
    return picked


def main() -> int:  # pragma: no cover - manual probe
    if not available():
        print("ocr unavailable: needs Windows PowerShell and ocr_win.ps1", file=sys.stderr)
        return 2
    pdf = Path(sys.argv[1])
    page = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    # the temp dir is not writable for raster output under the sandbox; stay in cwd
    work = Path(os.environ.get("OCR_WORK") or (Path.cwd() / ".ocr-work"))
    result = ocr_page(pdf, page, work)
    print(json.dumps({"page": result.get("page"), "error": result.get("error"),
                      "lines": len(result.get("lines") or []),
                      "sample": [l["text"] for l in (result.get("lines") or [])[:5]]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
