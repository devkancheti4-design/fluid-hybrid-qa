#!/usr/bin/env python3
import argparse, hashlib, html, math, os, re, shutil, sqlite3, subprocess, time
from collections import deque

STOP = {
    "the","and","was","for","that","with","from","this","are","were","have","has","had",
    "not","but","what","all","when","can","there","use","each","which","their","will",
    "other","about","out","many","then","them","these","some","her","would","make","like",
    "him","into","time","look","two","more","write","see","number","way","could","people",
    "than","first","water","been","call","who","its","now","find","long","down","day","did",
    "get","come","made","may","part","also","new","one","three","years","year","used","such",
    "most","only","over","after","where","well","through","back","much","before","good","same",
    "another","around","however","during","between","under","while","both","being","those",
    "since","against","within","without","states","united"
}
MONTHS = (
    "January_", "February_", "March_", "April_", "May_", "June_",
    "July_", "August_", "September_", "October_", "November_", "December_"
)

def slug(name):
    s = re.sub(r"[^a-zA-Z0-9_]", "_", name.strip())
    s = re.sub(r"_+", "_", s).strip("_")
    return ("art_" + s if not s or s[0].isdigit() else s)[:60]

def is_date_hub(fn):
    return (fn.startswith("art_") and fn[4:].isdigit()) or fn.startswith(MONTHS)

def semantic_vec_64(tokens, dims=64):
    vec = [0] * dims
    for tok in tokens[:1500]:
        h = int(hashlib.blake2b(tok.encode(), digest_size=8).hexdigest(), 16)
        vec[h % dims] += 1 if (h >> 16) & 1 else -1
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return "".join(f"{max(0, min(15, int(((v / norm) + 1.0) * 7.5))):x}" for v in vec)

def iter_articles(filepath):
    title, in_text, buf = None, False, []
    with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            if "<title>" in line and "</title>" in line:
                m = re.search(r"<title>(.*?)</title>", line)
                if m:
                    title = html.unescape(m.group(1)).strip()
            elif "<text" in line:
                in_text = True
                start = line.find(">") + 1
                if "</text>" in line:
                    if title:
                        yield title, line[start:line.find("</text>")]
                    title, in_text, buf = None, False, []
                else:
                    buf.append(line[start:])
            elif in_text:
                if "</text>" in line:
                    buf.append(line[:line.find("</text>")])
                    if title:
                        yield title, "".join(buf)
                    title, in_text, buf = None, False, []
                else:
                    buf.append(line)

def setup_dependencies(work_dir):
    fc_dir = os.path.join(work_dir, "fluidcompressor")
    if not os.path.exists(os.path.join(fc_dir, "fluid")):
        print("[1/5] Cloning and building FluidCompressor...")
        s = "/"
        url = f"https:{s}{s}github.com{s}devkancheti4-design{s}fluidcompressor.git"
        subprocess.run(["git", "clone", url, fc_dir], check=True)
        subprocess.run(["./build.sh"], cwd=fc_dir, check=True)
    return fc_dir

def ensure_corpus(work_dir, dataset):
    path = os.path.join(work_dir, dataset)
    if not os.path.exists(path):
        zip_path = path + ".zip"
        s = "/"
        url = f"http:{s}{s}mattmahoney.net{s}dc{s}{dataset}.zip"
        print(f"[2/5] Downloading {dataset}.zip...")
        subprocess.run(["curl", "-C", "-", "--retry", "20", "-L", "-o", zip_path, url], check=True)
        subprocess.run(["unzip", "-o", zip_path, "-d", work_dir], check=True)
    return path
