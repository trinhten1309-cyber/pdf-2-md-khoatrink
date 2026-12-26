"""So bản chép (8B gốc / 4B gốc / 4B LoRA) với lớp chữ của bản PDF chữ: độ phủ từ, số mất, số bịa, slide_problem."""
import json, re, sys, glob, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import pypdfium2 as pdfium
from pdf2md.figures.slides import slide_problem
from pdf2md.figures.vlm import extract_code
S = os.environ.get('FT_WORK', '/tmp/ftwork')  # thư mục làm việc (docs/SESSION_HANDOFF.md)
ref = pdfium.PdfDocument(f'{S}/ref/SAPP_ACCA_SBR_Slide_Present_2425ver3.pdf')
cmap = json.load(open(f'{S}/cut/sbr_scan_cut30_map.json'))
def pagetext(n):
    t = ref[n - 1].get_textpage().get_text_range()
    return t
def words(t): return {w.lower() for w in re.findall(r"[A-Za-z]{3,}", t)}
def nums(t): return {x.lstrip('0') for x in re.findall(r"\d[\d,.]*\d|\d", re.sub(r"<[^>]+>", " ", t)) if len(x.replace(',', '').replace('.', '').lstrip('0')) >= 2} - {''}
HEAD = {'your', 'notes'}
def score(n, code):
    pt = pagetext(n)
    rw, cw = words(pt) - HEAD, words(code)
    rn, cn = {x.replace(',', '') for x in nums(pt)}, {x.replace(',', '') for x in nums(code)}
    rn.discard(str(n)); 
    return {'recall': len(rw & cw) / max(1, len(rw)), 'extra_words': len(cw - rw - HEAD),
            'lost_nums': sorted(rn - cn), 'bad_nums': sorted(cn - rn),
            'problem': slide_problem(code, pt, None, 0.8, '')}
sets = {}
b8 = {}
for f in glob.glob(f'{S}/final/_work/slides/*.json') + glob.glob(f'{S}/final/output/_work/slides/*.json'):
    r = json.load(open(f)); k = int(f.split('/')[-1][:-5])
    code = r.get('output') or r.get('rejected')
    if code: b8[cmap[str(k)] + 1] = code
sets['8B gốc'] = b8
for name, fn in (('4B gốc', 'eval_base4b.json'), ('4B train', 'eval_lora4b.json')):
    try: d = json.load(open(f'{S}/res/{fn}'))
    except FileNotFoundError: continue
    sets[name] = {int(k): extract_code(v['output'])[1] for k, v in d.items() if v.get('output')}
pages = sorted(int(v) + 1 for v in cmap.values())
out = {}
for name, s in sets.items():
    rows = {n: score(n, s[n]) for n in pages if n in s}
    out[name] = rows
    R = list(rows.values())
    print(f"{name}: {len(R)} trang | phủ chữ TB {sum(r['recall'] for r in R)/max(1,len(R)):.3f} | "
          f"số mất {sum(len(r['lost_nums']) for r in R)} | số lạ {sum(len(r['bad_nums']) for r in R)} | "
          f"đạt kiểm tra {sum(r['problem'] is None for r in R)}")
json.dump(out, open(f'{S}/scores.json', 'w'), ensure_ascii=False, indent=1, default=str)
