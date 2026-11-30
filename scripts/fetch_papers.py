"""Download a bounded local PDF cache from the reviewed bibliography.

The PDFs are ignored by Git. Sources and acquisition hashes stay reviewable.
Usage: python scripts/fetch_papers.py --as-of 2026-11-30
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--as-of",required=True,help="Acquisition date YYYY-MM-DD")
    parser.add_argument("--only",nargs="*")
    args=parser.parse_args()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",args.as_of):
        parser.error("Date ISO attendue")
    refs=[]
    for catalog in sorted((ROOT/"research").glob("*references.json")):
        refs.extend(json.loads(catalog.read_text(encoding="utf-8"))["references"])
    directory=ROOT/"research/papers"
    directory.mkdir(parents=True,exist_ok=True)
    report_path=ROOT/"research/downloads.json"
    existing=json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else []
    report={item["id"]:item for item in existing}
    total=sum(p.stat().st_size for p in directory.glob("*.pdf"))
    for ref in refs:
        if args.only and ref["id"] not in args.only:
            continue
        if not re.fullmatch(r"[a-z0-9-]+",ref["id"]):
            raise ValueError("Identifiant de référence invalide")
        target=directory/(ref["id"]+".pdf")
        item=dict(id=ref["id"],as_of=args.as_of,reference_url=ref["url"],status="reference_only")
        if not target.exists():
            errors=[]
            for url in ref["pdf_urls"]:
                if not url.startswith("https://"):
                    raise ValueError("HTTPS requis")
                partial=target.with_suffix(".pdf.part")
                result=subprocess.run(["curl.exe","--fail","--location","--silent","--show-error",
                                       "--max-time","40","--max-filesize","15000000",
                                       "--output",str(partial),url],capture_output=True,text=True)
                valid=partial.exists() and partial.read_bytes()[:5]==b"%PDF-"
                size=partial.stat().st_size if partial.exists() else 0
                if result.returncode==0 and valid and total+size<=50_000_000:
                    partial.replace(target)
                    total+=size
                    item["download_url"]=url
                    break
                errors.append(dict(url=url,error=(result.stderr.strip() or "Not a PDF / total cache limit")[:500]))
                if partial.exists():
                    partial.unlink()
            if not target.exists():
                item["errors"]=errors
        if target.exists():
            content=target.read_bytes()
            item.update(status="downloaded",local_path=target.relative_to(ROOT).as_posix(),
                        bytes=len(content),sha256=hashlib.sha256(content).hexdigest())
            if "download_url" not in item:
                item["download_url"]=report.get(ref["id"],{}).get("download_url")
            previous=report.get(ref["id"],{})
            if previous.get("sha256")==item["sha256"] and "pages" in previous:
                item["pages"]=previous["pages"]
        report[ref["id"]]=item
        report_path.write_text(json.dumps(list(report.values()),indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
        print(f"{ref['id']}: {item['status']}",flush=True)
    print(f"Cache local : {total/1e6:.2f} MB",flush=True)


if __name__=="__main__":
    main()
