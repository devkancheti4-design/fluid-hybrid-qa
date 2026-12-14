import re, os, math, hashlib, html, time

t0 = time.time()
os.makedirs("enwik9_repo", exist_ok=True)

STOP = {"the","and","was","for","that","with","from","this","are","were","have","has","had","not","but","what","all","when","can","there","use","each","which","their","will","other","about","out","many","then","them","these","some","her","would","make","like","him","into","time","look","two","more","write","see","number","way","could","people","than","first","water","been","call","who","its","now","find","long","down","day","did","get","come","made","may","part","also","new","one","two","three","years","year","used","such","most","only","over","after","where","well","through","back","much","before","good","same","another","around","however","during","between","under","while","both","being","those","since","against","within","without","states","united"}

MONTHS = ("January_", "February_", "March_", "April_", "May_", "June_", "July_", "August_", "September_", "October_", "November_", "December_")

def slug(name):
    s = re.sub(r"[^a-zA-Z0-9_]", "_", name.strip())
    s = re.sub(r"_+", "_", s).strip("_")
    if not s or s[0].isdigit():
        s = "art_" + s
    return s[:60]

def is_date_or_number_hub(fn):
    if fn.startswith("art_") and fn[4:].isdigit():
        return True
    if fn.startswith(MONTHS):
        return True
    return False

def semantic_vec_64(tokens, dims=64):
    vec = [0] * dims
    for tok in tokens[:1500]:
        h = int(hashlib.blake2b(tok.encode(), digest_size=8).hexdigest(), 16)
        vec[h % dims] += 1 if (h >> 16) & 1 else -1
    norm = math.sqrt(sum(v*v for v in vec)) or 1.0
    return "".join(f"{max(0, min(15, int(((v/norm) + 1.0) * 7.5))):x}" for v in vec)

def iter_articles(filepath):
    title = None
    in_text = False
    buf = []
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
                    end = line.find("</text>")
                    if title:
                        yield title, line[start:end]
                    title, in_text, buf = None, False, []
                else:
                    buf.append(line[start:])
            elif in_text:
                if "</text>" in line:
                    end = line.find("</text>")
                    buf.append(line[:end])
                    if title:
                        yield title, "".join(buf)
                    title, in_text, buf = None, False, []
                else:
                    buf.append(line)

print("Pass 1: Collecting valid non-date article titles from 1 GB enwik9...")
valid_titles = set()
for raw_title, _ in iter_articles("enwik9"):
    if ":" in raw_title:
        continue
    fn = slug(raw_title)
    if not is_date_or_number_hub(fn):
        valid_titles.add(fn)

print(f"Found {len(valid_titles)} valid concept nodes in {time.time()-t0:.1f}s. Pass 2: Writing vectorized AST modules...")
written = set()
count = 0
for raw_title, body in iter_articles("enwik9"):
    if ":" in raw_title:
        continue
    fn = slug(raw_title)
    if fn not in valid_titles or fn in written:
        continue
    if body.lstrip().lower().startswith("#redirect"):
        continue
    written.add(fn)

    raw_links = re.findall(r"\[\[(.*?)(?:\|.*?)?\]\]", body)
    links = []
    seen_l = set()
    for m in raw_links:
        if ":" in m:
            continue
        l_fn = slug(m)
        if l_fn in valid_titles and l_fn != fn and l_fn not in seen_l:
            seen_l.add(l_fn)
            links.append(l_fn)
            if len(links) >= 20:
                break

    clean = re.sub(r"<!--.*?-->", " ", body, flags=re.S)
    clean = html.unescape(clean)
    clean = re.sub(r"\{\{.*?\}\}|<.*?>|[^a-zA-Z\s]", " ", clean).lower()
    tokens = [w for w in clean.split() if len(w) > 2 and w not in STOP]

    hex_v = semantic_vec_64(tokens)
    top_kw = "_".join(list(dict.fromkeys(tokens))[:6])

    imp = "\n".join(f"from {c} import {c}" for c in links)
    calls = "\n    ".join(f"{c}()" for c in links) if links else "pass"
    code = f'{imp}\ndef {fn}(v="{hex_v}_{top_kw}"):\n    {calls}\n'
    with open(f"enwik9_repo/{fn}.py", "w", encoding="utf-8") as out:
        out.write(code)
    count += 1
    if count % 25000 == 0:
        print(f"  Written {count} modules ({time.time()-t0:.1f}s)...")

print(f"Done! Built {count} clean 64-nibble AST modules in {time.time()-t0:.1f}s.")
