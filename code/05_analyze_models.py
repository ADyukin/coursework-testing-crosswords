"""Расчеты задания 5. Итоговый отчет строится только при полных 900 ответах."""
import csv
import importlib.util
import json
from collections import Counter, defaultdict
from pathlib import Path
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]


def load(name, file):
    spec=importlib.util.spec_from_file_location(name,ROOT/'code'/file)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


human=load('human','05_human_agreement.py')
runner=load('experiment','05_run_experiment.py')
KINDS=human.KINDS
MODELS=[m['name'] for m in runner.MODELS]
INVALID='нет ответа'


def majority(values):
    assert len(values)==3
    counts=Counter(values)
    for value,n in counts.items():
        if n>=2:
            return value
    return values[0]


def aggregate(rows):
    groups=defaultdict(list)
    for r in rows:
        groups[(r['model'],r['instruction'],int(r['cogneme_id']))].append(r)
    results={}
    for key,items in groups.items():
        items.sort(key=lambda r:int(r['run_no']))
        assert [int(r['run_no']) for r in items]==[1,2,3],key
        kinds=[r['predicted_completeness']+' '+r['predicted_definiteness'] if r['parse_ok']=='да' else INVALID for r in items]
        methods=[r['predicted_sense_method'] if r['parse_ok']=='да' else INVALID for r in items]
        kind=majority(kinds)
        representative=next(r for r,k in zip(items,kinds) if k==kind)
        parts=kind.split(' ',1) if kind!=INVALID else [INVALID,INVALID]
        results[key]=dict(model=key[0],instruction=key[1],cogneme_id=key[2],kind=kind,
                          completeness=parts[0],definiteness=parts[1],sense_method=majority(methods),
                          stable=INVALID not in kinds and len(set(kinds))==1,
                          rationale=representative['rationale'],rationale_run_no=int(representative['run_no']),
                          runs=kinds,methods=methods)
    return results


def metric_plot(metrics,key,title,filename,human_line=None):
    image=Image.new('RGB',(1800,1020),'white');d=ImageDraw.Draw(image)
    d.text((70,40),title,font=human.font(43,True),fill='black')
    d.text((70,105),'Основы тестирования · три запуска · A1 без примеров, A2 с примерами',font=human.font(24),fill='#555555')
    values=[metrics[m][i][key] for m in MODELS for i in ['A1','A2']]
    low=min(-.10,min(v for v in values if v is not None)-.10)
    top,bottom,left,right=210,780,200,1700
    yy=lambda v:bottom-(v-low)/(1-low)*(bottom-top)
    for tick in [low,0,.25,.5,.75,1]:
        y=yy(tick);d.line((left,y,right,y),fill='#dddddd',width=2)
        d.text((90,y-14),f'{tick:.2f}',font=human.font(23),fill='#444444')
    if human_line is not None:
        y=yy(human_line)
        for x in range(left,right,24):d.line((x,y,min(x+12,right),y),fill='#444444',width=3)
        d.text((left,y-35),f'Разметчики: κ = {human_line:.3f}',font=human.font(23),fill='#444444')
    for n,m in enumerate(MODELS):
        center=470+500*n
        for dx,instruction,color in [(-100,'A1','#222222'),(35,'A2','#aaaaaa')]:
            value=metrics[m][instruction][key]
            if value is None:continue
            y=yy(value);zero=yy(0);x=center+dx
            d.rectangle((x,min(y,zero),x+95,max(y,zero)),fill=color)
            d.text((x,y-34 if value>=0 else y+8),f'{value:.3f}',font=human.font(24,True),fill='black')
        d.text((center-150,845),m,font=human.font(29,True),fill='black')
    for x,label,color in [(100,'A1','#222222'),(400,'A2','#aaaaaa')]:
        d.rectangle((x,940,x+30,970),fill=color);d.text((x+45,937),label,font=human.font(28),fill='black')
    image.save(ROOT/'figures'/filename)


def confusion_plot(matrices,instruction):
    image=Image.new('RGB',(2300,1600),'white');d=ImageDraw.Draw(image)
    d.text((65,35),f'Матрицы ошибок моделей · инструкция {instruction}',font=human.font(46,True),fill='black')
    d.text((65,105),'Строки: эталон. Столбцы: модель. В ячейках — число когнем; эталон содержит 13 когнем.',font=human.font(25),fill='#555555')
    for panel,m in enumerate(MODELS):
        x0=80+panel*750;y0=360;step=106;matrix=matrices[m]
        d.text((x0,215),m,font=human.font(32,True),fill='black')
        for j in range(6):
            d.text((x0+j*step+35,300),str(j+1) if j<5 else 'Нет',font=human.font(25,True),fill='black')
        for i,row in enumerate(matrix):
            d.text((x0-28,y0+i*step+36),str(i+1),font=human.font(25,True),fill='black')
            for j,value in enumerate(row):
                shade=255-round(180*value/max(1,max(map(max,matrix))))
                box=(x0+j*step,y0+i*step,x0+(j+1)*step,y0+(i+1)*step)
                d.rectangle(box,fill=(shade,shade,shade),outline='#aaaaaa',width=2)
                d.text((box[0]+40,box[1]+32),str(value),font=human.font(33,True),fill='white' if shade<110 else 'black')
    d.text((70,980),'Обозначения видов когнем (общие для строк и столбцов)',font=human.font(32,True),fill='black')
    for i,kind in enumerate(KINDS):d.text((80,1040+i*70),f'{i+1}. {kind}',font=human.font(28),fill='black')
    d.text((80,1430),'Нет — итоговый ответ не разобран; такие ответы считаются ошибочными.',font=human.font(28),fill='black')
    image.save(ROOT/'figures/05_models_confusion.png')


def main():
    rows=list(csv.DictReader((ROOT/'data/05_llm_classification.csv').open(encoding='utf-8',newline=''),delimiter=';'))
    if len(rows)!=900:
        raise SystemExit(f'Расчет итогов отложен: получено {len(rows)}/900 ответов. Неполные данные не выдаются за итоговые.')
    expected={(m,i,c,r) for m in MODELS for i in ['A1','A2'] for c in range(1,51) for r in [1,2,3]}
    keys=[(r['model'],r['instruction'],int(r['cogneme_id']),int(r['run_no'])) for r in rows]
    assert len(set(keys))==900 and set(keys)==expected
    source={(r['model'],r['instruction'],r['cogneme_id'],r['run_no']):r for r in runner.selected_records()}
    assert len(source)==900
    for r in rows:
        rec=source[(r['model'],r['instruction'],int(r['cogneme_id']),int(r['run_no']))]
        assert r['raw_answer']==rec['raw_answer']
        obj=runner.base.parse_answer(rec['raw_answer'])
        assert (r['parse_ok']=='да')==(obj is not None)
        if obj is None:
            assert all(not r[k] for k in ['predicted_completeness','predicted_definiteness','predicted_sense_method','rationale'])
        else:
            for key,source_key in [('predicted_completeness','completeness'),('predicted_definiteness','definiteness'),('predicted_sense_method','sense_method'),('rationale','rationale')]:assert r[key]==obj[source_key]
    result=aggregate(rows)
    reference={int(r['cogneme_id']):r for r in csv.DictReader((ROOT/'report/05_reference.csv').open(),delimiter=';')}
    cards={c['cogneme_id']:c for c in json.loads((ROOT/'data/02_cognemes.json').read_text())['cognemes']}
    human_results=json.loads((ROOT/'report/05_human_results.json').read_text())
    metrics={}
    for m in MODELS:
        metrics[m]={}
        for instruction in ['A1','A2']:
            part={}
            for key in ['completeness','definiteness','kind']:
                part[key]=human.agreement([reference[c][key] for c in reference],[result[m,instruction,c][key] for c in reference])
            part['kind_kappa']=part['kind']['kappa']
            part['stability']=sum(result[m,instruction,c]['stable'] for c in cards)/50
            part['sense_method_match']=sum(result[m,instruction,c]['sense_method']==cards[c]['sense_method'] for c in cards)/50
            metrics[m][instruction]=part
    means={i:sum(metrics[m][i]['kind_kappa'] for m in MODELS)/3 for i in ['A1','A2']}
    assert all(v is not None for v in means.values())
    best=max(['A1','A2'],key=lambda i:means[i])
    labels=KINDS+[INVALID]
    matrices={m:[[sum(reference[c]['kind']==x and result[m,best,c]['kind']==y for c in reference) for y in labels] for x in KINDS] for m in MODELS}
    assert all(sum(map(sum,matrices[m]))==len(reference) for m in MODELS)
    pairs=[]
    for i,a in enumerate(MODELS):
        for b in MODELS[i+1:]:
            # Два отсутствующих ответа не являются совпадением классификации.
            aa=[result[a,best,c]['kind'] if result[a,best,c]['kind']!=INVALID else INVALID+':'+a for c in cards]
            bb=[result[b,best,c]['kind'] if result[b,best,c]['kind']!=INVALID else INVALID+':'+b for c in cards]
            pairs.append(dict(model_a=a,model_b=b,**human.agreement(aa,bb)))
    errors=[]
    for m in MODELS:
        for instruction in ['A1','A2']:
            for c in reference:
                item=result[m,instruction,c]
                if item['kind']!=reference[c]['kind']:
                    representative=next(r for r in rows if r['model']==m and r['instruction']==instruction and int(r['cogneme_id'])==c and int(r['run_no'])==item['rationale_run_no'])
                    errors.append(dict(**item,word=cards[c]['word'],clue=cards[c]['clue_base'] or cards[c]['clue'],reference_kind=reference[c]['kind'],raw_answer=representative['raw_answer']))
    unique_errors=len({e['cogneme_id'] for e in errors})
    output=dict(complete=True,rows=len(rows),models=MODELS,metrics=metrics,mean_kind_kappa=means,best_instruction=best,
                confusion_matrices=matrices,pairwise=pairs,reference_count=len(reference),human_kind_kappa=human_results['metrics']['kind']['kappa'],
                parse_failures=dict(Counter(r['model'] for r in rows if r['parse_ok']=='нет')),
                aggregation=list(result.values()),errors=errors,unique_error_cognemes=unique_errors,error_requirement_met=unique_errors>=5,
                errors_best_instruction=[e for e in errors if e['instruction']==best])
    (ROOT/'report/05_models_results.json').write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
    metric_plot(metrics,'kind_kappa','Каппа моделей по виду когнемы','05_models_kappa.png',human_results['metrics']['kind']['kappa'])
    metric_plot(metrics,'stability','Устойчивость классификации моделей','05_models_stability.png')
    confusion_plot(matrices,best)
    lines=['# Задание 5. Результаты эксперимента LLM','',f'Получены все 900 ответов. Эталон: {len(reference)} когнем. Параметры генерации оставлены по умолчанию. Инструкции не изменялись.','',
           '| Модель | Инструкция | Полнота: доля / κ | Определенность: доля / κ | Вид: доля / κ | Устойчивость | Способ смысла |',
           '|---|---|---:|---:|---:|---:|---:|']
    for m in MODELS:
        for i in ['A1','A2']:
            x=metrics[m][i]
            measures=[f'{x[k]["agreement"]:.3f} / {x[k]["kappa"]:.3f}' for k in ['completeness','definiteness','kind']]
            lines.append(f'| {m} | {i} | '+ ' | '.join(measures)+f' | {x["stability"]:.3f} | {x["sense_method_match"]:.3f} |')
    lines+=['',f'Лучшая инструкция: **{best}**. Средняя каппа по виду: A1 = {means["A1"]:.4f}; A2 = {means["A2"]:.4f}.','',
            'Итоговый вид и способ смысла определены независимо по большинству трех запусков; при трех разных ответах использован запуск 1. «Нет ответа» участвует как отсутствие классификации, всегда ошибочно относительно эталона. Устойчивость засчитывается только при трех одинаковых допустимых видах. В попарной каппе совпадающие отсутствия ответа не засчитываются как согласие: используются разные служебные категории для моделей.','',
            f'Каппа разметчиков по виду: {human_results["metrics"]["kind"]["kappa"]:.4f}. Это ориентир задания, но не математическая верхняя граница каппы моделей: согласие разметчиков посчитано по 50 когнемам, а моделей с эталоном — по 13 отобранным совпадениям. Эталон несбалансирован: 12 полных однозначных и одна неполная неоднозначная когнема. Обобщение на остальные виды ограничено.','',
            '| Пара моделей | Доля совпадений, все 50 | Каппа |','|---|---:|---:|']
    for p in pairs:lines.append(f'| {p["model_a"]} / {p["model_b"]} | {p["agreement"]:.3f} | {p["kappa"]:.3f} |')
    lines+=['','## Ошибки относительно эталона','',f'По обеим инструкциям обнаружено {len(errors)} случаев ошибок, затрагивающих {unique_errors} различные когнемы эталона. Требование разобрать не менее пяти различных ошибочных когнем по этим данным не выполнено: пятой такой когнемы нет. Ниже разобраны все имеющиеся случаи; повторения слова у разных моделей или инструкций не выдаются за новые когнемы. Исходные разметки, ответы и правила агрегации не изменялись.','', 'Причины описывают расхождения с авторским эталоном, а не устанавливают абсолютную истинность его оценок. В случаях неразобранного ответа поля CSV пусты по правилам; обоснование ниже цитируется отдельно из исходного текста ответа, без исправления результата классификации.']
    for n,e in enumerate(errors,1):
        if e['kind']==INVALID:
            reason='В двух запусках из трех модель записала способ смысла как «defиниция» или «definiция», смешав латинские и русские буквы. Такого значения в перечне инструкции нет. Хотя полнота и определенность в этих исходных ответах совпадают с эталоном, по правилу задания вся строка считается неразобранной. Два неразобранных запуска дают итог «нет ответа». Это ошибка соблюдения формата, а не подтвержденное непонимание термина.'
            try:
                raw_rationale=json.loads(e['raw_answer']).get('rationale','')
            except (ValueError,AttributeError):raw_rationale=''
        else:
            reason='Модель сочла общее описание достаточным и сузила смысл слова до контекста юзабилити-тестирования. Авторы согласованно оценили эту когнему как неполную и неоднозначную. Формула «окружение или обстоятельства, определяющие смысл» не уточняет вид окружения или обстоятельств; модель использовала указанную тему как основание для единственного предметного смысла. Поэтому разошлись оба признака. Ссылки на ISO в обоснованиях Nemotron являются утверждениями модели и здесь не подтверждаются как факты.'
            raw_rationale=''
        lines += ['',f'### {n}. {e["word"]} — {e["model"]}, {e["instruction"]}', '',f'Формула смысла в запросе: {e["clue"]}', '',f'Эталон: {e["reference_kind"]}. Итог модели: {e["kind"]}.', '',f'Обоснование модели (запуск {e["rationale_run_no"]}): {e["rationale"] or raw_rationale or "Не извлечено: ответ не разобран."}', '',f'Причина расхождения: {reason}']
    lines+=['','## Вывод','', 'A2 выбрана формально: средняя каппа 0 выше, чем отрицательная средняя каппа A1. При A2 все три модели присвоили всем 13 когнемам эталона один вид — «полная однозначная». Поэтому 12/13 совпадений (92.3%) сочетаются с нулевой каппой: совпадения целиком объясняются преобладанием одного вида в эталоне. Это не свидетельство надежного различения пяти видов. У GPT-OSS 20B рост показателей A2 связан в том числе с устранением ошибок формата A1. Согласие разметчиков по виду 0.065 выше нулевой каппы моделей при A2.']
    (ROOT/'report/05_models_analysis.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps(dict(rows=900,best_instruction=best,mean_kind_kappa=means,errors=len(errors)),ensure_ascii=False))


if __name__=='__main__':
    main()
