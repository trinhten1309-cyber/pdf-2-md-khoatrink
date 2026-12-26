"""LoRA Qwen3-VL-4B: ảnh trang scan SAPP SBR -> Markdown (đáp án lấy từ bản PDF chữ). Chạy trên Kaggle 2x T4.

GPU1: chép 30 trang test bằng Qwen 4B gốc + prompt chi tiết (song song).
GPU0: train LoRA (prompt ngắn) rồi chép 30 trang test bằng bản đã train.
"""
import glob, json, math, os, random, subprocess, sys, tarfile, time

W = "/kaggle/working"
D = "/tmp/ftdata"
MODEL = "Qwen/Qwen3-VL-4B-Instruct"
SHORT = "Transcribe this study-book page into clean Obsidian Markdown."
MAX_TOK = int(os.environ.get("MAX_TOK", "2600"))
TRAIN_MIN = float(os.environ.get("TRAIN_MIN", "80"))
T0 = time.time()


def log(m):
    line = f"[{time.time() - T0:6.0f}s] {m}"
    print(line, flush=True)
    open(f"{W}/train.log", "a").write(line + "\n")



TRAIN_PAGES = [6, 7, 12, 13, 18, 24, 34, 35, 36, 39, 44, 47, 48, 50, 55, 58, 59, 61, 63, 64, 69, 72, 73, 79, 81, 83, 85, 89, 93, 94, 95, 97, 98, 104, 113, 115, 116, 117, 119, 120, 123, 127, 132, 135, 136, 137, 144, 147, 149, 150, 151, 152, 154, 164, 168, 169, 170, 172, 182, 191, 194, 199, 202, 204, 205, 206, 223, 230, 232, 236, 237, 242, 245, 249, 251, 252, 254, 257, 261, 262, 263, 266, 271, 272, 278, 280, 281, 282, 283, 299, 300, 308, 314, 330, 331, 333, 334, 340, 357, 360, 365, 366, 367, 371, 372, 374, 375, 391, 392, 393, 394, 398, 399, 404, 406, 407, 410, 415, 418, 420, 422, 423, 426, 428, 429, 435, 439, 440, 442, 451, 458, 462, 468, 470, 471, 476, 479, 485, 487, 488, 493, 495, 496, 502, 509, 510, 513, 514, 521, 522, 523, 525, 526, 527, 530, 533, 539, 540, 551, 554, 558, 568, 578, 580, 582, 586, 587, 592, 593, 594, 595, 596, 599, 602, 606, 607, 612, 613, 619, 620, 621, 622, 623, 626, 629, 638, 639, 640, 641, 643, 647, 648, 649, 651, 655, 660, 662, 665, 666, 669, 673, 674, 675, 679, 683, 686, 692, 694, 696, 697, 698, 700, 701, 702, 708, 709, 710, 711, 712, 713, 714, 717, 718, 720, 721, 724, 730, 731, 733, 735, 736, 739, 740, 741, 743, 747, 748, 751, 756, 758, 764, 768, 769, 771, 775, 776, 779, 780, 783, 785, 790, 792, 793, 794, 795, 796, 820, 821, 823, 828, 829, 830, 834, 836, 837, 839, 840, 841, 842, 843, 845, 846, 847, 849, 850, 852, 853, 857, 863, 875, 877, 878, 884, 889, 891, 893, 894, 895, 896, 898, 899, 902, 905, 906, 909, 911, 912, 913, 915, 917, 919, 921, 925, 927, 929, 932, 938, 939, 943, 948, 950, 951, 954, 955, 956, 959, 960, 963, 970, 971, 972, 973, 974, 975, 976, 977, 981, 986, 989, 996, 998, 999, 1003, 1004, 1005, 1006, 1007, 1008, 1009, 1010, 1014, 1015, 1016, 1019, 1020, 1021, 1022, 1023, 1025, 1027, 1031, 1034, 1035, 1036, 1037, 1042, 1044, 1045, 1046, 1060, 1062, 1063, 1065, 1066, 1070, 1076, 1077, 1078, 1081, 1082, 1087, 1089, 1090, 1092, 1094, 1095, 1104, 1107, 1108, 1110, 1113, 1118, 1123, 1128, 1129, 1131, 1132, 1133, 1135, 1140, 1141, 1145, 1146, 1150, 1152, 1155, 1164, 1165, 1167, 1169, 1173, 1174, 1177, 1178, 1179, 1181, 1184, 1185, 1186, 1190, 1192, 1193, 1194, 1196, 1198, 1208, 1209, 1211, 1212, 1214, 1224, 1225, 1228, 1230, 1231, 1232, 1233, 1236, 1241, 1242, 1243, 1246, 1251, 1261, 1262, 1269, 1274, 1281, 1282, 1283, 1284, 1286, 1290, 1294, 1296, 1297, 1315, 1317, 1322, 1331, 1332, 1333, 1336, 1351, 1373, 1377, 1387, 1389, 1392, 1403]
VAL_PAGES = [14, 101, 200, 320, 359, 397, 591, 632, 786, 859, 920, 1049, 1088, 1160, 1188, 1222, 1223, 1295, 1316, 1371]
TEST_PAGES = [107, 141, 160, 178, 188, 239, 285, 303, 311, 327, 345, 381, 385, 387, 402, 437, 445, 545, 548, 560, 571, 584, 634, 869, 983, 1039, 1058, 1206, 1306, 1384]
SLIDE_PROMPT = 'The image is one whole slide/page of a study book (page {{page}}). It contains diagrams, boxes, numbered\nsteps, formulas or tables. Rewrite the ENTIRE page as clean, easy-to-read Obsidian Markdown for a student.\n\nHow to write each element:\n- Slide title → "## ", section headings → "### ", sub-headings → "#### ". Ignore the running header at the\n  top right, the page number, logos, icons and the empty "Your Notes" panel.\n- Hierarchy / mind map / boxes connected to a central box → a NESTED BULLET LIST: parent box as the bullet,\n  its child boxes indented under it ("  - "). Keep the parent → child relationships exactly as drawn.\n- Numbered steps (01, 02, 03… or 1, 2, 3 in circles) → a numbered list where each number is followed by the\n  text that belongs to that step: "1. What is the real issue?". Never write the numbers alone.\n- Formulas drawn with boxes and operator signs (=, +, −, ×, ÷) → ONE line of text with the signs exactly as\n  drawn, e.g. "**Cost model:** Carrying amount = Cost − Accumulated depreciation − Accumulated impairment loss".\n  Look carefully at every sign: "−" (minus) and "=" (equals) are different. Signs are often drawn as grey\n  bars between the boxes: ONE short bar is "−", TWO stacked bars are "=". A formula has only one "=".\n  Two formulas on the page (e.g. cost model and revaluation model) → two separate lines, each with its own label.\n- Arrows / flows → "A → B" inside the bullets, only where an arrow is actually drawn. A row "cause ➡ result"\n  becomes one line "cause → result" (keep rows as rows, do not turn them into columns).\n- A vertical flow of rows, each row = a label box + an explanation box, with arrows between rows → one\n  line per row in order, "**Label** — explanation" (bullets of the explanation box as sub-bullets), and\n  "↓" on its own line between rows only where an arrow is drawn. Never summarise or shorten the explanations.\n- Arrow shapes that carry a label and point (left, right, up…) to a box are separate CASES, not a chain:\n  one line per arrow, "**label** → text of the box it points to", e.g.\n  "- **Finite useful life** → **must be** amortized on a systematic basis over that life." Never chain the\n  cases one after another and never put a box before its own label.\n- A timeline (a line with dates and labels) → one line in left-to-right order, e.g.\n  "1 April 20X1 → July (**Suspension**) → 31 December 20X1".\n- Labels placed on a decorative shape (zigzag line, circle, puzzle, pencil, icons) with no arrows between them\n  → a plain bullet list in reading order, with no arrows.\n- A column of separate items marked by dots, chevrons or a dashed side line (a list of points, criteria or\n  conditions) → a plain bullet list, one item per bullet. It is NOT a flow: never join the items with "→".\n- A grid of boxes with a title bar and column headings → a simple Markdown table (one column per heading),\n  or one "####" heading per column with its items as bullets. Keep every heading with its own items.\n- Real tables (rows and columns of data, calculations, Dr/Cr entries) → a simple Markdown pipe table\n  (| a | b |), no colours or styles; leave a cell empty if it is empty.\n- A table or box grid with MERGED cells (a label spanning several rows, e.g. "Initial cost of PPE" printed\n  sideways along a column of boxes; a box spanning several columns; one box split into two sub-rows) → a\n  plain HTML <table> that copies the exact layout with rowspan / colspan, e.g.\n  <table><tr><td rowspan="4"><b>Initial cost of PPE</b></td><td colspan="2"><b>Purchase price</b> less any\n  ...</td></tr><tr><td colspan="2">...</td></tr><tr><td rowspan="2">Directly attributable costs</td><td>Employee\n  ...</td></tr><tr><td>Site preparation ...</td></tr>...</table>\n  Use <b> for bold and <br> for line breaks inside cells; no style, class, colour or width attributes.\n  Never leave a box\'s neighbour cell empty because you forgot a colspan.\n- Journal entries written in a box (Dr … / Cr …) → under the box\'s title, one line per Dr/Cr line, in the\n  same order, e.g. "#### Revaluation gain" then "- Dr PPE" / "- Cr Other Comprehensive Income *(Revaluation\n  surplus)*". Do not centre anything.\n- A box with a title bar and a body (e.g. "Gain from disposal" over "Debit Cash / Credit Gain on disposal /\n  Credit PPE") is ONE box: the body lines belong to that title. Never split title and body into two separate\n  branches. Example: "**Disposal proceeds > Carrying amount** → **Gain from disposal**:" then its Dr/Cr lines.\n- Annotation bubbles / side notes that point at a word or a paragraph → put the note in italics in brackets\n  right after the word or paragraph it points to, e.g.\n  "**Required:** **Discuss** *(Refer to ACCA)* the **ethical** *(Sub-requirement 1)* and\n  **accounting implications** *(Sub-requirement 2)* of the above situations…". Do not draw them as boxes.\n- Key point / definition / example boxes → "> [!note] Title" callouts.\n- The result must be understandable WITHOUT the image: keep every piece of text next to the text it belongs to.\n- Every title printed on a banner, arrow shape, coloured box or segment (e.g. "Costs to obtain a contract")\n  becomes a "####" heading, and the text written beside it (its explanation, conditions, bullets) goes\n  directly under that heading. Never drop such a title and never merge two titles\' texts.\n- Keep **bold** where the page is bold. Do NOT use Mermaid. Do NOT use HTML except for merged-cell tables.\n\nThe exact text of the page, extracted from the PDF, is given below. Use it to spell every word and number\nexactly. Every word of it (except the running header and page number) must appear in your answer, and you\nmust NOT add any word or number that is not printed on the page: no extra titles, group names, step names,\nicon descriptions or facts you know about the topic.\n\nPDF text of the page (exact wording, but the order and layout may be scrambled):\n<<<\n{{page_text}}\n>>>\n\nOutput ONLY the Markdown in one ```markdown code block, with no explanation before or after it.\n'


def build_data():
    """Tạo dữ liệu ngay trên Kaggle: ảnh trang scan (dataset sbr-scan) + Markdown trang đó từ bản PDF chữ
    (pdf2md-out-sbr)."""
    import re
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pypdfium2"], check=True)
    import pypdfium2 as pdfium
    os.makedirs(f"{D}/img", exist_ok=True)
    open(f"{D}/slide_prompt.md", "w").write(SLIDE_PROMPT)
    arc = glob.glob("/kaggle/input/**/pdf2md-output.tar.gz", recursive=True)
    if arc:
        tarfile.open(arc[0]).extractall("/tmp/outsbr")
        md_path = glob.glob("/tmp/outsbr/**/SAPP_ACCA_SBR_Slide_Present_2425ver3.md", recursive=True)[0]
    else:
        md_path = glob.glob("/kaggle/input/**/SAPP_ACCA_SBR_Slide_Present_2425ver3.md", recursive=True)[0]
    md = open(md_path).read()
    p = re.split(r'<div align="right"><sub>— PDF p\.(\d+) —</sub></div>', md)
    secs = {int(p[i]): p[i + 1].strip() for i in range(1, len(p), 2)}
    scans = [f for f in glob.glob("/kaggle/input/**/*.pdf", recursive=True) if "SAPP" in os.path.basename(f)]
    log(f"PDF tìm thấy: {scans}")
    doc = pdfium.PdfDocument(scans[0])
    assert len(doc) == 1404, len(doc)
    assert not doc[364].get_textpage().get_text_range().strip(), "không phải bản scan"
    for name, pages in (("train", TRAIN_PAGES), ("val", VAL_PAGES), ("test", TEST_PAGES)):
        with open(f"{D}/{name}.jsonl", "w") as f:
            for n in pages:
                rel = f"img/p{n:04d}.jpg"
                doc[n - 1].render(scale=2.0).to_pil().convert("RGB").save(f"{D}/{rel}", "JPEG", quality=85)
                f.write(json.dumps({"page": n, "image": rel, "target": secs.get(n, "")}, ensure_ascii=False) + "\n")
    log("đã tạo dữ liệu")


def setup():
    if not os.path.exists(f"{D}/test.jsonl"):
        build_data()
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-U", "transformers>=4.57", "peft>=0.13",
                    "accelerate"], check=True)


def rows(name):
    return [json.loads(l) for l in open(f"{D}/{name}.jsonl")]


def load(dev, dtype):
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor
    m = AutoModelForImageTextToText.from_pretrained(MODEL, dtype=dtype, device_map={"": dev},
                                                   attn_implementation="sdpa")
    return m, AutoProcessor.from_pretrained(MODEL)


def image(p):
    from PIL import Image
    return Image.open(f"{D}/{p}").convert("RGB")


def generate(model, proc, im, prompt, max_new=3000):
    import torch
    msgs = [{"role": "user", "content": [{"type": "image", "image": im}, {"type": "text", "text": prompt}]}]
    inp = proc.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_dict=True,
                                   return_tensors="pt").to(model.device)
    with torch.inference_mode():
        out = model.generate(**inp, max_new_tokens=max_new, do_sample=False, repetition_penalty=1.05)
    return proc.batch_decode(out[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)[0].strip()


def ok_text(s):
    return len(s) > 20 and s.count("!!!") < 3 and len(set(s)) > 15


def pick_dtype(dev):
    """fp16 nhanh trên T4 nhưng Qwen 4B có thể tràn số: thử một trang, rác thì dùng fp32."""
    import torch
    m, p = load(dev, torch.float16)
    r = rows("val")[0]
    t = time.time()
    s = generate(m, p, image(r["image"]), SHORT, 400)
    log(f"thử fp16 ({time.time() - t:.0f}s): {s[:200]!r}")
    if ok_text(s):
        return m, p, torch.float16
    del m
    torch.cuda.empty_cache()
    m, p = load(dev, torch.float32)
    return m, p, torch.float32


def run_eval(model, proc, prompt_fn, out_name):
    res = {}
    for r in rows("test"):
        t = time.time()
        try:
            res[r["page"]] = {"output": generate(model, proc, image(r["image"]), prompt_fn(r)),
                              "seconds": round(time.time() - t, 1)}
        except Exception as e:  # noqa: BLE001
            res[r["page"]] = {"error": repr(e)}
        log(f"{out_name} p{r['page']}: {res[r['page']].get('seconds')}s")
        json.dump(res, open(f"{W}/{out_name}.json", "w"), ensure_ascii=False, indent=1)


def base_worker():
    """GPU1: Qwen 4B gốc với prompt chi tiết của pipeline (trang scan: không có lớp chữ)."""
    m, p, dt = pick_dtype("cuda:0")  # CUDA_VISIBLE_DEVICES=1
    log(f"base dtype {dt}")
    tpl = open(f"{D}/slide_prompt.md").read()
    run_eval(m, p, lambda r: tpl.replace("{{page}}", f"PDF {r['page']}").replace("{{page_text}}", ""), "eval_base4b")


def encode(proc, r, prompt):
    im = image(r["image"])
    user = [{"role": "user", "content": [{"type": "image", "image": im}, {"type": "text", "text": prompt}]}]
    full = user + [{"role": "assistant", "content": [{"type": "text", "text": r["target"]}]}]
    t_prompt = proc.apply_chat_template(user, tokenize=False, add_generation_prompt=True)
    t_full = proc.apply_chat_template(full, tokenize=False)
    assert t_full.startswith(t_prompt), (t_prompt[-80:], t_full[:200])
    enc = proc(text=[t_full], images=[im], return_tensors="pt")
    n_prompt = proc(text=[t_prompt], images=[im], return_tensors="pt")["input_ids"].shape[1]
    labels = enc["input_ids"].clone()
    labels[:, :n_prompt] = -100
    enc["labels"] = labels
    return enc


def train_worker():
    import torch
    from peft import LoraConfig, get_peft_model
    model, proc, dt = pick_dtype("cuda:0")
    log(f"train dtype {dt}")
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model.enable_input_require_grads()
    cfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
                     target_modules=r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)")
    model = get_peft_model(model, cfg)
    for n, p in model.named_parameters():
        if p.requires_grad:
            p.data = p.data.float()
    model.print_trainable_parameters()
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=1e-4, weight_decay=0.0)
    scaler = torch.amp.GradScaler("cuda", enabled=dt == torch.float16)
    data = rows("train")
    random.seed(0)
    random.shuffle(data)
    accum, total = 8, math.ceil(len(data) / 8)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 5) * max(0.05, 1 - s / total))

    def val_loss():
        model.eval()
        ls = []
        with torch.no_grad(), torch.autocast("cuda", dtype=torch.float16, enabled=dt == torch.float16):
            for r in rows("val"):
                enc = encode(proc, r, SHORT).to("cuda:0")
                ls.append(model(**enc).loss.item())
        model.train()
        return sum(ls) / len(ls)

    log(f"val loss trước train: {val_loss():.4f}")
    model.train()
    t_start, step, run = time.time(), 0, []
    for i, r in enumerate(data):
        try:
            enc = encode(proc, r, SHORT).to("cuda:0")
            if enc["input_ids"].shape[1] > MAX_TOK:
                log(f"bỏ mẫu p{r['page']}: {enc['input_ids'].shape[1]} token")
                continue
            with torch.autocast("cuda", dtype=torch.float16, enabled=dt == torch.float16):
                loss = model(**enc).loss / accum
            if not torch.isfinite(loss):
                log(f"loss không hữu hạn ở mẫu p{r['page']}, bỏ qua")
                continue
            scaler.scale(loss).backward()
            run.append(loss.item() * accum)
        except Exception as e:  # noqa: BLE001 - một mẫu lỗi (thiếu bộ nhớ) không dừng cả lượt train
            log(f"lỗi ở mẫu p{r['page']}: {e!r}"[:400])
            del e
            torch.cuda.empty_cache()
            continue
        finally:
            enc = loss = None
        if (i + 1) % accum == 0 or i + 1 == len(data):
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            scaler.step(opt)
            scaler.update()
            opt.zero_grad()
            sched.step()
            step += 1
            log(f"bước {step}/{total} loss {sum(run) / len(run):.4f}")
            run = []
        if (time.time() - t_start) / 60 > TRAIN_MIN:
            log(f"hết {TRAIN_MIN} phút train, dừng ở mẫu {i + 1}/{len(data)}")
            break
    model.save_pretrained(f"{W}/lora")
    try:
        log(f"val loss sau train: {val_loss():.4f}")
    except Exception as e:  # noqa: BLE001
        log(f"val loss lỗi: {e!r}"[:300])
    model.eval()
    run_eval(model, proc, lambda r: SHORT, "eval_lora4b")


if __name__ == "__main__":
    role = sys.argv[1] if len(sys.argv) > 1 else "main"
    if role == "base":
        base_worker()
    elif role == "train":
        train_worker()
    else:
        setup()
        subprocess.run("nvidia-smi", shell=True)
        me = os.path.abspath(__file__)
        pt = subprocess.Popen([sys.executable, me, "train"], env={**os.environ, "CUDA_VISIBLE_DEVICES": "0"},
                              stderr=subprocess.PIPE, text=True)
        err = pt.communicate()[1] or ""
        open(f"{W}/train_stderr.log", "w").write(err[-20000:])
        log(f"xong: train exit {pt.returncode}; stderr cuối: {err[-1500:]}")
        log(f"tổng {time.time() - T0:.0f}s")
