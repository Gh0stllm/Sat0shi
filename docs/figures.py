"""Rebuild the GitHub figures with Python 3.9+ and the files in this checkout."""
from pathlib import Path
import json
from html import escape
from xml.etree import ElementTree as ET

here = Path(__file__).resolve().parent
root = here.parent
receipt = json.loads((root/'bitcoin/receipt.json').read_text())
audit = json.loads((root/'regtest/evidence/audit.json').read_text())
ink, paper, sun, amber, sand = '#0c0c0d', '#fff1dc', '#ff921d', '#ffc66f', '#e7bb8a'
css = """
text{font-family:ui-monospace,'SFMono-Regular',Consolas,'Liberation Mono',monospace}
.sans{font-family:Arial,Helvetica,sans-serif;font-weight:700}
@media (prefers-reduced-motion:no-preference){
.twinkle{animation:pulse 3s ease-in-out infinite alternate}
.packet{stroke-dasharray:16 124;animation:flow 3.4s linear infinite}
.cursor{animation:pulse 1s steps(2,end) infinite alternate}
@keyframes flow{to{stroke-dashoffset:-140}}
@keyframes pulse{from{opacity:.3}to{opacity:1}}
}
"""
def write(name,title,h,s):
    svg=f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1200" height="{h}" viewBox="0 0 1200 {h}" role="img" aria-labelledby="heading">
<title id="heading">{escape(title)}</title>
<style>{css}</style>
<rect width="1200" height="{h}" fill="{ink}"/>
{s}
</svg>
'''
    ET.fromstring(svg)
    (here/'art'/f'{name}.svg').write_text(svg)

def text(x,y,label,n=24,color=paper,anchor='start',kind='',spacing=0):
    return f'<text x="{x}" y="{y}" fill="{color}" font-size="{n}" text-anchor="{anchor}" class="{kind}" letter-spacing="{spacing}">{escape(str(label))}</text>\n'

def bar(x,y,w,h,color):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{color}"/>\n'

def wire(path):
    return f'<path d="{path}" stroke="#81451e" stroke-width="3" fill="none"/><path d="{path}" stroke="{amber}" stroke-width="4" fill="none" stroke-dasharray="16 124" class="packet"/>'

def glyphs():
    # Each integer describes one seven-pixel row. The zero has a diagonal cut.
    letters = {'S':[63,127,96,126,63,3,127,126], 'A':[62,127,99,99,127,127,99,99],
        'T':[127,127,28,28,28,28,28,28], '0':[62,127,103,107,115,99,127,62],
        'H':[99,99,99,127,127,99,99,99], 'I':[126,126,24,24,24,24,126,126]}
    s=''
    for i,g in enumerate('SAT0SHI'):
        d=''.join(f'M{x} {y}h1v1h-1z' for y,row in enumerate(letters[g]) for x in range(7) if row & (64>>x))
        s+=f'<path transform="translate({62+i*86} 113) scale(10.6 11.8)" fill="{sun if i==3 else paper}" d="{d}"/>'
    return s

def hero():
    landscape=(root/'mainnet-site/site/horizon.svg').read_text()
    scene=landscape[landscape.index('<defs>'):landscape.index('</svg>')]
    s=f'''<defs><linearGradient id="shade"><stop offset=".36" stop-color="{ink}"/><stop offset=".65" stop-color="{ink}" stop-opacity="0"/></linearGradient>
    <linearGradient id="edge" x2="0" y2="1"><stop stop-color="{ink}"/><stop offset=".28" stop-color="{ink}" stop-opacity="0"/><stop offset=".82" stop-color="{ink}" stop-opacity="0"/><stop offset="1" stop-color="{ink}"/></linearGradient></defs>
    <g transform="translate(205 3) scale(2.95)" shape-rendering="crispEdges">{scene}</g>'''
    s+=bar(0,0,1200,348,'url(#edge)')+bar(0,0,1200,348,'url(#shade)')
    for i,(x,y) in enumerate([(708,58),(1134,51),(771,130),(1028,68),(615,64),(688,246)]):
        s+=f'<g transform="translate({x} {y}) scale(2.2)" class="twinkle" style="animation-delay:-{i*.59}s"><use xlink:href="#star" fill="{amber}"/></g>'
    s+=bar(63,55,12,12,sun)+text(92,69,'GH0ST    /    BITCOIN SCRIPT',22,amber,spacing=2)
    s+=glyphs()+text(60,270,'A language model inside a Bitcoin transaction.',26,paper,kind='sans',spacing=-.4)
    s+=bar(60,340,1080,2,'#452a19')+bar(60,340,146,3,sun)
    for x,label in [(60,'V12'),(220,'TAPROOT'),(486,'ORDINALS'),(802,'BLOCK  '+format(receipt['height'],','))]:
        s+=text(x,391,label,23,sand,spacing=2)
    s+=bar(1120,371,18,21,sun).replace('<rect','<rect class="cursor"')
    write('horizon','SAT0SHI by GH0ST · A language model inside a Bitcoin transaction',426,s)

def pipeline():
    s=text(53,61,'01   /   REVEAL',22,amber)+text(1147,61,'BITCOIN SCRIPT',22,sand,'end',spacing=2)
    s+=bar(53,86,1094,2,'#4e301b')
    for x,label,sub in [(202,'Prompt','32 ASCII bytes'),(600,'Classifier','50,000 parameters'),(998,'Decoder','2 × 24 steps')]:
        s+=text(x,300,label,36,paper,'middle','sans')+text(x,345,sub,24,sand,'middle')
    for x in [307,718]:
        s+=wire(f'M{x} 188h171')+f'<path d="M{x+158} 178l12 10 -12 10" stroke="{sun}" fill="none" stroke-width="3"/>'
    for i,w in enumerate([153,119,164,87,52]):
        s+=bar(125,130+i*25,w,10,[sun,amber,sun,paper,amber][i])
    s+=bar(190,226,13,16,sun).replace('<rect','<rect class="cursor"')
    for y in range(7):
        for x in range(13):
            color=[sun,amber,'#663511','#9b4d13',paper][(x*x+y*7+x*y*13)%5]
            s+=bar(501+x*15.5,128+17*y,12,12,color)
    for i,h in enumerate([55,77,41,98,123,62,76,52,93,64,34,57]):
        s+=bar(914+i*15,188-h/2,10,h,[amber,sun,paper][i%3])
    s+=bar(53,386,1094,2,'#4e301b')+text(53,445,'02   /   REPLAY',22,amber)
    s+=text(1147,445,'FIRST THREE WORDS',22,sand,'end',spacing=2)
    for i,(n,word) in enumerate(zip(receipt['tokens'][0],receipt['answer'].split()[:3])):
        x=[202,600,998][i]
        s+=text(x,512,'ID '+str(n),25,amber,'middle')+text(x,577,word,51,paper,'middle','sans')
        if i<2:s+=wire(f'M{x+102} 534h185')
    write('execution','Bitcoin Script turns 32 bytes into two word sequences. Replay reads IDs 130, 349 and 323 as I am SAT0SHI.',634,s)

def layout():
    parts=audit['parts']
    groups=[('Display vocabulary',['display']),('ASCII parser',['ascii']),('Dictionary',['dictionary']),
        ('Features',['features']),('Classifier',['classifier']),('Rules + context',['disambiguation','retain_context']),
        ('First word table + walk',['transitions_0','walk_0']),('Second table + walk',['transitions_1','walk_1']),('Checksum',['checksum'])]
    sizes=[sum(parts[k] for k in keys) for _,keys in groups]
    total=sum(sizes)
    assert total==audit['program_bytes']==88971
    s=text(52,69,'Compiled program',40,paper,kind='sans')+text(1148,67,f'{total:,} BYTES',25,sun,'end',spacing=2)
    x=52
    colors=['#d89b68','#ad622e','#ecae4c','#b97a36','#ff8a12','#bc6e24','#ffbf66','#ffe0a6','#fff5c9']
    for i,((name,_),n,color) in enumerate(zip(groups,sizes,colors)):
        w=n/total*1096
        s+=bar(x,111,w,63,color)
        x+=w
        y=243+i*46
        s+=bar(52,y-19,17,17,color)+text(89,y,name,24)
        s+=bar(455,y-16,441,12,'#29211d')+bar(455,y-16,441*n/max(sizes),12,color)
        s+=text(1022,y,f'{n:,}',24,paper,'end')+text(1148,y,f'{100*n/total:.1f}%',22,sand,'end')
    write('program','Byte layout of the 88,971-byte SAT0SHI v12 program',665,s)

if __name__=='__main__':
    hero()
    pipeline()
    layout()
