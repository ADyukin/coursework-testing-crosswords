"""Подбор пяти связанных сеток. Исходная картотека не изменяется."""
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GROUPS = [
    ('Основы тестирования и документация', [1,2,7,8,9,10,11,12,13,20]),
    ('Свойства и проверка программ', [14,15,16,17,18,19,21,43,48,49]),
    ('Анализ требований и сценарии', [3,4,5,6,22,23,24,25,26,50]),
    ('Качество требований', [27,28,29,30,31,32,33,34,35,44]),
    ('Пользователь и удобство', [36,37,38,39,40,41,42,45,46,47]),
]

def cells(entry, words):
    r,c,dr,dc=entry['row'],entry['col'],int(entry['direction']=='down'),int(entry['direction']=='across')
    return [(r+dr*i,c+dc*i,ch) for i,ch in enumerate(words[entry['cogneme_id']])]

def board(entries, words):
    b={}
    for e in entries:
        for r,c,ch in cells(e,words):
            if (r,c) not in b: b[r,c]=[ch,set()]
            assert b[r,c][0]==ch
            b[r,c][1].add(e['direction'])
    return b

def allowed(e, b, words):
    cs=cells(e,words); dr=int(e['direction']=='down');dc=1-dr
    if any(not(0<=r<20 and 0<=c<20) for r,c,ch in cs):return 0
    if (cs[0][0]-dr,cs[0][1]-dc) in b or (cs[-1][0]+dr,cs[-1][1]+dc) in b:return 0
    cross=0
    for r,c,ch in cs:
        if (r,c) in b:
            if b[r,c][0]!=ch or e['direction'] in b[r,c][1]:return 0
            cross+=1
        elif (r+dc,c+dr) in b or (r-dc,c-dr) in b:return 0
    # Исключаем отдельные касания углами. Диагонали вокруг настоящего
    # пересечения допустимы только при наличии общей соединяющей клетки.
    occupied=set(b)|{(r,c) for r,c,ch in cs}
    for r,c,ch in cs:
        for rr,cc in [(r-1,c-1),(r-1,c+1),(r+1,c-1),(r+1,c+1)]:
            if (rr,cc) in occupied and (r,cc) not in occupied and (rr,c) not in occupied:
                return 0
    return cross

def solve(ids,words,seed):
    rng=random.Random(seed)
    for attempt in range(12000):
        first=rng.choice(ids) if attempt%4 else max(ids,key=lambda i:len(words[i]))
        es=[dict(cogneme_id=first,direction='across',row=10,col=(20-len(words[first]))//2)]
        while len(es)<10:
            b=board(es,words);used={e['cogneme_id'] for e in es};opts=[]
            for idx in ids:
                if idx in used:continue
                for pos,ch in enumerate(words[idx]):
                    for (r,c),(letter,dirs) in b.items():
                        if ch!=letter:continue
                        for direction in ['across','down']:
                            e=dict(cogneme_id=idx,direction=direction,row=r-(pos if direction=='down' else 0),col=c-(pos if direction=='across' else 0))
                            cross=allowed(e,b,words)
                            if not cross:continue
                            occupied=list(b)+[(rr,cc) for rr,cc,_ in cells(e,words)]
                            h=max(r for r,c in occupied)-min(r for r,c in occupied)+1
                            w=max(c for r,c in occupied)-min(c for r,c in occupied)+1
                            balance=abs(sum(x['direction']=='across' for x in es)+(direction=='across')-(len(es)+1)/2)
                            score=cross*6-(h*w)/85-balance*0.4+rng.random()*5
                            opts.append((score,e))
            if not opts:break
            opts.sort(key=lambda t:t[0],reverse=True)
            es.append(rng.choice(opts[:min(4,len(opts))])[1])
        if len(es)==10:
            occupied=list(board(es,words));r0=min(r for r,c in occupied);c0=min(c for r,c in occupied)
            for e in es:e['row']-=r0;e['col']-=c0
            starts=sorted({(e['row'],e['col']) for e in es})
            for e in es:e['number']=starts.index((e['row'],e['col']))+1
            return sorted(es,key=lambda e:(e['number'],e['direction']))
    raise RuntimeError(f'Нет решения для {ids}')

def validate(data,words):
    allids=[]
    for cw in data['crosswords']:
        es=cw['entries'];assert len(es)==10
        assert 0<cw['rows']<=20 and 0<cw['cols']<=20
        b=board(es,words);paths=[{(r,c) for r,c,ch in cells(e,words)} for e in es]
        for r,c in b:
            for rr,cc in [(r-1,c-1),(r-1,c+1),(r+1,c-1),(r+1,c+1)]:
                assert not ((rr,cc) in b and (r,cc) not in b and (rr,c) not in b), 'Касание углами'
        graph={i:{k for k in range(10) if i!=k and paths[i]&paths[k]} for i in range(10)}
        assert all(graph.values())
        visited={0};todo=[0]
        while todo:
            for k in graph[todo.pop()]-visited:visited.add(k);todo.append(k)
        assert len(visited)==10
        starts=sorted({(e['row'],e['col']) for e in es})
        for i,e in enumerate(es):
            assert e['number']==starts.index((e['row'],e['col']))+1
            others=board(es[:i]+es[i+1:],words)
            assert allowed(e,others,words)>0
            assert all(0<=r<cw['rows'] and 0<=c<cw['cols'] for r,c,ch in cells(e,words))
        allids.extend(e['cogneme_id'] for e in es)
    assert sorted(allids)==list(range(1,51))

def main():
    source=json.loads((ROOT/'data/02_cognemes.json').read_text())
    words={c['cogneme_id']:c['word'] for c in source['cognemes']}
    result={'crosswords':[]}
    for i,(title,ids) in enumerate(GROUPS,1):
        es=solve(ids,words,2700+i);b=board(es,words)
        result['crosswords'].append(dict(crossword_no=i,title=title,rows=max(r for r,c in b)+1,cols=max(c for r,c in b)+1,entries=es))
        print(i,title,result['crosswords'][-1]['rows'],result['crosswords'][-1]['cols'],flush=True)
    validate(result,words)
    (ROOT/'data/04_crosswords.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print('Все пять сеток прошли проверку')

if __name__=='__main__':main()
