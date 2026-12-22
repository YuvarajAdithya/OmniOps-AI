"""Import text/Markdown or structured CSV through the same secured HTTP APIs as the UI."""
import argparse
import csv
import getpass
from pathlib import Path
import httpx
from app.languages import LANGUAGES


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("kind",choices=["document","orders"])
    parser.add_argument("path",type=Path)
    parser.add_argument("--url",default="http://127.0.0.1:8080")
    parser.add_argument("--email",required=True)
    parser.add_argument("--source-id")
    parser.add_argument("--synthetic",action="store_true")
    parser.add_argument("--language",choices=LANGUAGES,default="en")
    args=parser.parse_args()
    if not args.url.startswith("https://") and not args.url.startswith(("http://localhost:","http://127.0.0.1:")):
        parser.error("Use HTTPS for remote servers")
    with httpx.Client(base_url=args.url,timeout=120) as client:
        auth=client.post("/api/auth/login",json={"email":args.email,"password":getpass.getpass("Password: ")})
        auth.raise_for_status()
        client.headers["Authorization"]="Bearer "+auth.json()["access_token"]
        if args.kind=="document":
            result=client.post("/api/knowledge",json={"source_id":args.source_id or args.path.stem,
                "title":args.path.stem.replace("_"," "),"text":args.path.read_text(encoding="utf-8"),"language":args.language,"synthetic":args.synthetic})
            result.raise_for_status(); print(result.json())
        else:
            with args.path.open(encoding="utf-8-sig",newline="") as source:
                for row in csv.DictReader(source):
                    row["synthetic"]=args.synthetic
                    result=client.post("/api/orders",json=row)
                    result.raise_for_status(); print(result.json())


if __name__=="__main__":
    main()
