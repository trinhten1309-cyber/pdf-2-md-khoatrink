"""Chọn trang train/val/test và tạo ảnh scan + đáp án Markdown (chạy cục bộ, kết quả KHÔNG đưa vào repo)."""
import re, json, random, sys
import pypdfium2 as pdfium
import os
S = os.environ.get('FT_WORK', '/tmp/ftwork')  # thư mục làm việc (docs/SESSION_HANDOFF.md)
md=open(f'{S}/outsbr/output/SAPP_ACCA_SBR_Slide_Present_2425ver3.md').read()
p=re.split(r'<div align="right"><sub>— PDF p\.(\d+) —</sub></div>', md)
secs={int(p[i]):p[i+1].strip() for i in range(1,len(p),2)}
test=[107,141,160,178,188,239,285,303,311,327,345,381,385,387,402,437,445,545,548,560,571,584,634,869,983,1039,1058,1206,1306,1384]
ban={t+d for t in test for d in (-1,0,1)}
ok=[]
for n,t in secs.items():
    if n in ban or re.search(r'!\[|<svg|mermaid|\[!quote\]|```',t): continue
    if len(re.findall(r'[A-Za-z]{2,}',t))<25: continue
    ok.append(n)
random.seed(20261226); random.shuffle(ok)
print('eligible',len(ok))
train=sorted(ok[:460]); val=sorted(ok[460:480])
doc=pdfium.PdfDocument(f'{S}/dl/SAPP_ACCA_SBR_Slide_Present_2425ver3.pdf')
def img(n):
    out=f'data/img/p{n:04d}.jpg'
    doc[n-1].render(scale=2.0).to_pil().convert('RGB').save(out,'JPEG',quality=85); return out
for name,pages in (('train',train),('val',val)):
    with open(f'data/{name}.jsonl','w') as f:
        for n in pages: f.write(json.dumps({'page':n,'image':img(n)[5:],'target':secs[n]},ensure_ascii=False)+'\n')
with open('data/test.jsonl','w') as f:
    for n in test: f.write(json.dumps({'page':n,'image':img(n)[5:],'target':secs.get(n,'')},ensure_ascii=False)+'\n')
L=sorted(len(secs[n]) for n in train); print('chars median',L[len(L)//2],'p95',L[int(.95*len(L))],'max',L[-1])
