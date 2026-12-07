"""Единая геометрия печатной верстки для переноса в Figma."""
import json
from pathlib import Path
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas
from pypdf import PdfReader
from importlib.machinery import SourceFileLoader

ROOT=Path(__file__).resolve().parents[1]
grid=SourceFileLoader('crossword_grid',str(ROOT/'code/04_build_crosswords.py')).load_module()
pdfmetrics.registerFont(TTFont('Print','/System/Library/Fonts/Supplemental/Arial.ttf'))
pdfmetrics.registerFont(TTFont('PrintBold','/System/Library/Fonts/Supplemental/Arial Bold.ttf'))
W,H=landscape(A4)

def wrap(text,width,size=11):
    lines=[];line=''
    for token in text.split():
        candidate=(line+' '+token).strip()
        if pdfmetrics.stringWidth(candidate,'Print',size)>width*0.94 and line:
            lines.append(line);line=token
        else:line=candidate
    if line:lines.append(line)
    return '\n'.join(lines)

def main():
    src=json.loads((ROOT/'data/02_cognemes.json').read_text());cards={c['cogneme_id']:c for c in src['cognemes']}
    data=json.loads((ROOT/'data/04_crosswords.json').read_text());grid.validate(data,{i:c['word'] for i,c in cards.items()})
    pages=[]
    for answered in [False,True]:
        for cw in data['crosswords']:
            texts=[]
            def text(s,x,y,width,size=11,bold=False):
                lines=wrap(s,width,size);h=len(lines.splitlines())*size*1.18
                texts.append(dict(text=lines,x=x,y=y,width=width,height=h+2,size=size,bold=bold));return h
            text(cw['title'],28,24,730,21,True)
            text('Дисциплина: '+src['discipline']+' · 10 слов',28,58,650,11)
            text('№ '+str(cw['crossword_no']),752,25,62,20,True)
            text('С ответами' if answered else 'Без ответов',28,78,300,9)
            cell=int(min(22,342/cw['cols'],420/cw['rows']));gw=cell*cw['cols'];gh=cell*cw['rows']
            gx=round(28+(342-gw)/2);gy=round(114+(420-gh)/2)
            occupied={};starts={}
            for e in cw['entries']:
                starts[e['row'],e['col']]=e['number']
                for r,c,ch in grid.cells(e,{i:c['word'] for i,c in cards.items()}):occupied[r,c]=ch
            cells=[dict(row=r,col=c,x=gx+c*cell,y=gy+r*cell,letter=ch if answered else '',number=str(starts.get((r,c),''))) for (r,c),ch in sorted(occupied.items())]
            items=[]
            for direction,label in [('across','По горизонтали'),('down','По вертикали')]:
                items.append(dict(heading=True,body=label))
                for e in sorted(cw['entries'],key=lambda x:x['number']):
                    if e['direction']!=direction:continue
                    c=cards[e['cogneme_id']]
                    items.append(dict(heading=False,body=f"{e['number']}. {c['clue']} ({len(c['word'])})"+(' — '+c['word'] if answered else '')))
            # Две колонки справа, списки последовательно перетекают в следующую.
            col=0;y=104;width=210
            for idx,item in enumerate(items):
                size=11;h=len(wrap(item['body'],width,size).splitlines())*12.98
                needed=h+5
                if item['heading'] and idx+1<len(items):needed+=len(wrap(items[idx+1]['body'],width,size).splitlines())*12.98+5
                if y+needed>536 and col==0:col=1;y=104
                assert y+h<=540,(cw['crossword_no'],answered,y,h)
                text(item['body'],380+col*224,y,width,11,item['heading']);y+=h+(9 if item['heading'] else 5)
            text('Авторы: '+', '.join(src['authors']),28,558,650,10)
            text(str(len(pages)+1)+' / 10',755,558,60,9)
            pages.append(dict(name=f"{len(pages)+1:02d} · {cw['title']} · "+('С ответами' if answered else 'Без ответов'),crossword_no=cw['crossword_no'],answered=answered,width=W,height=H,texts=texts,cells=cells,cell_size=cell))
    out=ROOT/'figures';out.mkdir(exist_ok=True)
    (out/'04_layout.json').write_text(json.dumps(pages,ensure_ascii=False,indent=2)+'\n')
    # Резервный воспроизводимый PDF из той же геометрии, позже заменяется экспортом Figma.
    pdf=canvas.Canvas(str(ROOT/'data/04_crosswords.pdf'),pagesize=(W,H))
    for page in pages:
        pdf.setFillColorRGB(1,1,1);pdf.rect(0,0,W,H,fill=1,stroke=0);pdf.setFillColorRGB(0,0,0)
        pdf.setLineWidth(1)
        edges=set()
        for c in page['cells']:
            x,y=c['x'],H-c['y']-page['cell_size'];size=page['cell_size']
            edges.update([(x,y,x+size,y),(x,y+size,x+size,y+size),(x,y,x,y+size),(x+size,y,x+size,y+size)])
            if c['number']:pdf.setFont('Print',5.5);pdf.drawString(x+1.5,y+size-6,c['number'])
            if c['letter']:pdf.setFont('Print',round(size*.57));pdf.drawCentredString(x+size/2,y+size*.5-round(size*.57)*.34,c['letter'])
        for x1,y1,x2,y2 in sorted(edges):pdf.line(x1,y1,x2,y2)
        for t in page['texts']:
            pdf.setFont('PrintBold' if t['bold'] else 'Print',t['size'])
            for i,line in enumerate(t['text'].splitlines()):pdf.drawString(t['x'],H-t['y']-t['size']-i*t['size']*1.18,line)
        pdf.setLineWidth(.4);pdf.line(28,H-548,W-28,H-548);pdf.showPage()
    pdf.save();assert len(PdfReader(ROOT/'data/04_crosswords.pdf').pages)==10
    print('Подготовлены 10 страниц; ширина/высота A4:',W,H)
    for p in pages:print(p['name'],'клеток',len(p['cells']),'текстовых блоков',len(p['texts']))

if __name__=='__main__':main()
