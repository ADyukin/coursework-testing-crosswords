"""Часть 1 задания 5. Вычисления по неизменным авторским оценкам."""
import csv
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parents[1]
KINDS=['полная однозначная','неполная однозначная','полная неоднозначная','неполная неоднозначная','неполная неизученная']

def read_annotations(path):
    with path.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f,delimiter=';'))
    assert len(rows)==50
    result={}
    for r in rows:
        idx=int(r['cogneme_id']);assert idx not in result
        assert r['completeness'] in ['полная','неполная']
        assert r['definiteness'] in ['однозначная','неоднозначная','неизученная']
        assert int(r['confidence']) in [1,2,3]
        r['kind']=r['completeness']+' '+r['definiteness'];assert r['kind'] in KINDS
        result[idx]=r
    assert sorted(result)==list(range(1,51))
    return result

def agreement(a,b):
    assert len(a)==len(b)>0
    n=len(a);ca=Counter(a);cb=Counter(b)
    observed=Fraction(sum(x==y for x,y in zip(a,b)),n)
    expected=sum((Fraction(ca[k]*cb[k],n*n) for k in set(a)|set(b)),Fraction(0))
    kappa=(observed-expected)/(1-expected) if expected!=1 else None
    # Повторный расчет из независимой таблицы сопряженности.
    counts=Counter(zip(a,b));labels=sorted(set(a)|set(b))
    trace=sum(counts[k,k] for k in labels)
    margins=sum(sum(counts[x,y] for y in labels)*sum(counts[y,x] for y in labels) for x in labels)
    assert observed==Fraction(trace,n) and expected==Fraction(margins,n*n)
    return dict(n=n,matches=int(observed*n),agreement=float(observed),expected_agreement=float(expected),kappa=float(kappa) if kappa is not None else None)

def font(size,bold=False):
    path='/System/Library/Fonts/Supplemental/Arial'+(' Bold' if bold else '')+'.ttf'
    return ImageFont.truetype(path,size)

def draw_agreement(metrics):
    im=Image.new('RGB',(1800,1020),'white');d=ImageDraw.Draw(im)
    d.text((80,45),'Согласие двух разметчиков',font=font(48,True),fill='#111111')
    d.text((80,112),'Основы тестирования · 50 когнем · исходные оценки сохранены',font=font(25),fill='#555555')
    left,right,top,bottom=260,1700,205,790;low=-.25;high=1.0
    yy=lambda value:bottom-(value-low)/(high-low)*(bottom-top)
    for tick in [-.25,0,.25,.5,.75,1]:
        y=yy(tick);d.line((left,y,right,y),fill='#dddddd',width=2)
        d.text((160,y-15),f'{tick:.2f}',font=font(24),fill='#555555')
    labels={'completeness':'Полнота','definiteness':'Определенность','kind':'Вид когнемы'}
    for i,(key,m) in enumerate(metrics.items()):
        center=480+i*480
        for dx,prop,color in [(-85,'agreement','#252525'),(35,'kappa','#9a9a9a')]:
            value=m[prop];x=center+dx;y=yy(value);zero=yy(0)
            d.rectangle((x,min(y,zero),x+95,max(y,zero)),fill=color)
            d.text((x-2,y-35 if value>=0 else y+8),f'{value:.3f}',font=font(25,True),fill='#111111')
        d.text((center-95,840),labels[key],font=font(28,True),fill='#111111')
    d.rectangle((80,935,112,967),fill='#252525');d.text((128,934),'Доля совпадений',font=font(25),fill='#111111')
    d.rectangle((540,935,572,967),fill='#9a9a9a');d.text((588,934),'Каппа Коэна',font=font(25),fill='#111111')
    im.save(ROOT/'figures/05_human_agreement.png')

def draw_matrix(matrix):
    im=Image.new('RGB',(1740,1400),'white');d=ImageDraw.Draw(im)
    d.text((70,40),'Матрица расхождений разметчиков',font=font(44,True),fill='#111111')
    d.text((70,103),'Строки — Дюкин А.В. · столбцы — Бакулин И. · число когнем',font=font(25),fill='#555555')
    x0,y0,step=500,350,195;mx=max(max(row) for row in matrix)
    short=['Полная\nоднозначная','Неполная\nоднозначная','Полная\nнеоднозначная','Неполная\nнеоднозначная','Неполная\nнеизученная']
    for i,label in enumerate(short):
        d.multiline_text((x0+i*step+8,205),label,font=font(22),fill='#111111',spacing=6)
        d.multiline_text((80,y0+i*step+65),label,font=font(27),fill='#111111',spacing=7)
        for k,value in enumerate(matrix[i]):
            shade=255-round(180*value/mx) if mx else 255
            box=(x0+k*step,y0+i*step,x0+(k+1)*step,y0+(i+1)*step)
            d.rectangle(box,fill=(shade,shade,shade),outline='#bbbbbb',width=2)
            d.text((box[0]+82,box[1]+70),str(value),font=font(42,True),fill='white' if shade<110 else '#111111')
    d.text((80,1355),'Нулевая строка или столбец означает отсутствие такой оценки, а не пропущенные данные.',font=font(22),fill='#555555')
    im.save(ROOT/'figures/05_human_confusion.png')

def main():
    a=read_annotations(ROOT/'data/03_annotations_1.csv');b=read_annotations(ROOT/'data/03_annotations_2.csv')
    cards={c['cogneme_id']:c for c in json.loads((ROOT/'data/02_cognemes.json').read_text())['cognemes']}
    ids=sorted(a)
    metrics={key:agreement([a[i][key] for i in ids],[b[i][key] for i in ids]) for key in ['completeness','definiteness','kind']}
    matrix=[[sum(a[i]['kind']==x and b[i]['kind']==y for i in ids) for y in KINDS] for x in KINDS]
    reference=[i for i in ids if a[i]['kind']==b[i]['kind']]
    assert sum(map(sum,matrix))==50 and sum(matrix[i][i] for i in range(5))==len(reference)
    dist={k:sum(a[i]['kind']==k for i in reference) for k in KINDS}
    result=dict(metrics=metrics,kind_order=KINDS,confusion_matrix=matrix,reference_count=len(reference),reference_ids=reference,reference_distribution=dist)
    (ROOT/'report/05_human_results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    with (ROOT/'report/05_reference.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.writer(f,delimiter=';');writer.writerow(['cogneme_id','word','completeness','definiteness','kind'])
        for i in reference:writer.writerow([i,cards[i]['word'],a[i]['completeness'],a[i]['definiteness'],a[i]['kind']])
    draw_agreement(metrics);draw_matrix(matrix)
    lines=['# Задание 5. Согласие разметчиков','', 'Часть 1 выполнена по 50 независимым оценкам каждого соавтора. Разметки объединены по cogneme_id, исходные файлы и оценки не изменены.','', '| Признак | Совпадений | Доля | Ожидаемая доля | Каппа Коэна |','|---|---:|---:|---:|---:|']
    names={'completeness':'Полнота','definiteness':'Определенность','kind':'Вид когнемы'}
    for k,m in metrics.items():lines.append(f"| {names[k]} | {m['matches']}/50 | {m['agreement']:.3f} | {m['expected_agreement']:.3f} | {m['kappa']:.3f} |")
    lines+=['','Каппа вычислена как (наблюдаемое согласие − ожидаемое согласие) / (1 − ожидаемое согласие). Расчет выполнен точными рациональными числами; показаны три знака после точки. Проверка повторена через таблицы сопряженности. Отрицательная каппа означает согласие ниже ожидаемого при независимых оценках с теми же распределениями категорий. Это результат эксперимента, основанием для исправления оценок он не является.','',f'## Эталон: {len(reference)} когнем','', '| Вид | Число |','|---|---:|']
    lines += [f'| {k} | {n} |' for k,n in dist.items()]
    lines+=['','Эталон включает только совпадения обоих признаков у двух разметчиков. Уверенность не используется как вес. Производная таблица сохранена в report/05_reference.csv, чтобы не помещать воспроизводимые данные в data.','', 'Из-за малого эталона и отсутствия части видов оценки моделей будут характеризовать только представленные виды и не позволят делать надежные выводы по отсутствующим категориям.','', '## Состояние эксперимента LLM','', 'Текущее число ответов и состояния моделей сохраняются в report/05_run_status.json. Показатели, выбор инструкции и разбор ошибок после полного сбора — в report/05_models_analysis.md; проверяемые расчеты — в code/05_analysis.ipynb. Ограничения разбора ошибок отмечены отдельно в анализе моделей.']
    (ROOT/'report/05_human_agreement.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
