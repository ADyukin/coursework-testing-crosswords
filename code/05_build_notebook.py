"""Заполнить шаблон Jupyter и при наличии 900 ответов выполнить его без API-вызовов."""
import argparse
import base64
import contextlib
import io
import json
import os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--execute',action='store_true')
    args=parser.parse_args()
    path=ROOT/'code/05_analysis.ipynb'
    notebook=json.loads(path.read_text())
    cells=[]

    def add(kind,text):
        cell=dict(cell_type=kind,id=f'analysis-{len(cells):02d}',metadata={},source=text.strip()+'\n')
        if kind=='code':cell.update(execution_count=None,outputs=[])
        cells.append(cell)

    add('markdown','''# Задание 5. Согласие разметчиков и классификация когнем LLM

Дисциплина: **Основы тестирования**. Авторы: Дюкин А.В., Бакулин И., группа 231-329.

Сравниваются неизменные авторские разметки и 900 реальных ответов трех моделей. Проверяется, дает ли инструкция A2 с примерами большую среднюю каппу по виду когнемы, чем A1. Ноутбук не вызывает API и не исправляет ответы; его можно выполнить повторно по сохраненным файлам.''')
    add('code','''from pathlib import Path
import csv, json, hashlib, importlib.util
from collections import Counter
import pandas as pd

candidates = [Path.cwd(), Path.cwd().parent, Path.cwd() / 'coursework_testing']
ROOT = next(p for p in candidates if (p / 'data/02_cognemes.json').exists())
def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'code' / filename)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
human = module('human', '05_human_agreement.py')
analysis = module('analysis', '05_analyze_models.py')
KINDS, MODELS = human.KINDS, analysis.MODELS
print('Модели:', ', '.join(MODELS))''')
    add('markdown','''## 1. Целостность исходных данных и полнота эксперимента

У каждого из 50 слов — две инструкции и три запуска для каждой модели. Неразобранный ответ остается одной из 900 строк; он не заменяется повторным запросом.''')
    add('code','''for filename, expected in json.loads((ROOT / 'report/05_input_hashes.json').read_text()).items():
    assert hashlib.sha256((ROOT / filename).read_bytes()).hexdigest() == expected, filename
with (ROOT / 'data/05_llm_classification.csv').open(encoding='utf-8', newline='') as f:
    rows = list(csv.DictReader(f, delimiter=';'))
expected = {(m, i, c, r) for m in MODELS for i in ['A1', 'A2'] for c in range(1, 51) for r in [1, 2, 3]}
keys = [(r['model'], r['instruction'], int(r['cogneme_id']), int(r['run_no'])) for r in rows]
assert len(keys) == len(set(keys)) == 900 and set(keys) == expected
print(pd.crosstab(pd.Series([r['model'] for r in rows], name='Модель'), pd.Series([r['instruction'] for r in rows], name='Инструкция')).to_string())
print('Неразобранные ответы:', dict(Counter(r['model'] for r in rows if r['parse_ok'] == 'нет')))''')
    add('markdown','''## 2. Согласие авторов и эталон

Каппа Коэна: κ = (pₒ − pₑ) / (1 − pₑ). pₒ — наблюдаемая доля совпадений, pₑ — ожидаемая доля при независимых оценках с теми же распределениями категорий. Эталон содержит только совпадения вида у двух авторов.''')
    add('code','''a = human.read_annotations(ROOT / 'data/03_annotations_1.csv')
b = human.read_annotations(ROOT / 'data/03_annotations_2.csv')
cards = {c['cogneme_id']: c for c in json.loads((ROOT / 'data/02_cognemes.json').read_text())['cognemes']}
human_metrics = {key: human.agreement([a[c][key] for c in a], [b[c][key] for c in a]) for key in ['completeness', 'definiteness', 'kind']}
reference = {c: a[c] for c in a if a[c]['kind'] == b[c]['kind']}
print(pd.DataFrame(human_metrics).T[['n', 'matches', 'agreement', 'kappa']].round(4).to_string())
print('Эталон:', len(reference), 'когнем')
print(pd.Series({k: sum(r['kind'] == k for r in reference.values()) for k in KINDS}).to_string())
assert set(reference) == set(json.loads((ROOT / 'report/05_human_results.json').read_text())['reference_ids'])''')
    add('markdown','''## 3. Сведение трех запусков и показатели моделей

Итоговый вид и способ смысла определяются независимо: большинство двух из трех; при трех разных значениях — запуск 1. Устойчивость требует трех одинаковых допустимых видов. Согласие с эталоном считается по его когнемам, устойчивость и способ смысла — по всем 50.''')
    add('code','''aggregated = analysis.aggregate(rows)
metrics, table = {}, []
for m in MODELS:
    metrics[m] = {}
    for instruction in ['A1', 'A2']:
        value = {key: human.agreement([reference[c][key] for c in reference], [aggregated[m, instruction, c][key] for c in reference]) for key in ['completeness', 'definiteness', 'kind']}
        value['stability'] = sum(aggregated[m, instruction, c]['stable'] for c in cards) / 50
        value['sense_method_match'] = sum(aggregated[m, instruction, c]['sense_method'] == cards[c]['sense_method'] for c in cards) / 50
        metrics[m][instruction] = value
        table.append({'Модель': m, 'Инструкция': instruction, 'Полнота, доля': value['completeness']['agreement'], 'Полнота, κ': value['completeness']['kappa'], 'Определенность, доля': value['definiteness']['agreement'], 'Определенность, κ': value['definiteness']['kappa'], 'Вид, доля': value['kind']['agreement'], 'Вид, κ': value['kind']['kappa'], 'Устойчивость': value['stability'], 'Способ смысла': value['sense_method_match']})
print(pd.DataFrame(table).round(4).to_string(index=False))''')
    add('markdown','''## 4. Лучшая инструкция, матрицы ошибок и попарное согласие

Лучшая инструкция определяется по средней каппе вида трех моделей. В матрицах строки — эталон, столбцы — модель. Отсутствие разобранной классификации вынесено в шестой столбец. При попарном сравнении два отсутствующих ответа не засчитываются как согласие: используются разные служебные категории для моделей.''')
    add('code','''means = {i: sum(metrics[m][i]['kind']['kappa'] for m in MODELS) / 3 for i in ['A1', 'A2']}
best = max(['A1', 'A2'], key=lambda i: means[i])
print('Средняя каппа:', means, 'Лучшая инструкция:', best)
saved = json.loads((ROOT / 'report/05_models_results.json').read_text())
assert best == saved['best_instruction'] and means == saved['mean_kind_kappa']
for m in MODELS:
    matrix = [[sum(reference[c]['kind'] == x and aggregated[m, best, c]['kind'] == y for c in reference) for y in KINDS + [analysis.INVALID]] for x in KINDS]
    assert sum(map(sum, matrix)) == len(reference)
    print(m)
    print(pd.DataFrame(matrix, index=range(1, 6), columns=list(range(1, 6)) + ['Нет ответа']).to_string())
pairwise = []
for n, first in enumerate(MODELS):
    for second in MODELS[n+1:]:
        first_values = [aggregated[first, best, c]['kind'] if aggregated[first, best, c]['kind'] != analysis.INVALID else 'нет ответа:' + first for c in cards]
        second_values = [aggregated[second, best, c]['kind'] if aggregated[second, best, c]['kind'] != analysis.INVALID else 'нет ответа:' + second for c in cards]
        pairwise.append({'Модель 1': first, 'Модель 2': second, **human.agreement(first_values, second_values)})
print(pd.DataFrame(pairwise).round(4).to_string(index=False))''')
    add('markdown','''## 5. Реальные ошибки и ограничения

Ниже — все случаи несовпадения итогового вида и эталона по обеим инструкциям. В эксперименте ошибки затронули только четыре различные когнемы: требование о пяти различных ошибочных когнемах не выполнено фактически. Полный разбор и причины расхождений приведены в `report/05_models_analysis.md`. Эталон мал и несбалансирован; согласие авторов по всем 50 словам не является математической верхней границей метрик на отобранных совпадениях.''')
    add('code','''seen = set()
for error in saved['errors']:
    seen.add(error['cogneme_id'])
    print(error['word'], '—', error['model'], error['instruction'])
    print('Формула:', error['clue'])
    print('Эталон:', error['reference_kind'], '| Модель:', error['kind'])
    print('Обоснование:', error['rationale'] or 'Не извлечено: ответ не разобран.', '\\n')
print('Различных ошибочных когнем:', len(seen))
print('Требование не менее пяти выполнено:', saved['error_requirement_met'])''')
    add('markdown','''## 6. Рисунки задания 5

Рисунки строятся программами из сохраненных ответов. Модели повторно не вызываются.''')
    add('code','''from PIL import Image as PILImage
_notebook_images = []
def show_png(name):
    path = ROOT / 'figures' / name
    with PILImage.open(path) as image:
        image.verify()
    if globals().get('_capture_images', False):
        _notebook_images.append(path)
        return
    try:
        from IPython.display import Image, display
        display(Image(filename=str(path)))
    except ImportError:
        _notebook_images.append(path)
for name in ['05_human_agreement.png', '05_human_confusion.png', '05_models_kappa.png', '05_models_stability.png', '05_models_confusion.png']:
    show_png(name)''')
    notebook['cells']=cells
    if args.execute:
        namespace={'__name__':'__notebook__','_capture_images':True}
        previous=Path.cwd()
        os.chdir(ROOT)
        try:
            count=0
            for cell in cells:
                if cell['cell_type']!='code':continue
                count+=1
                output=io.StringIO()
                with contextlib.redirect_stdout(output):
                    exec(compile(cell['source'],f'05_analysis.ipynb:cell-{count}','exec'),namespace)
                cell['execution_count']=count
                if output.getvalue():cell['outputs'].append(dict(output_type='stream',name='stdout',text=output.getvalue()))
                for image in namespace.get('_notebook_images',[]):
                    cell['outputs'].append(dict(output_type='display_data',metadata={},data={'image/png':base64.b64encode(image.read_bytes()).decode(),'text/plain':image.name}))
                if '_notebook_images' in namespace:namespace['_notebook_images']=[]
        finally:
            os.chdir(previous)
    path.write_text(json.dumps(notebook,ensure_ascii=False,indent=1)+'\n')
    print('Ноутбук сохранен; выполнен:',args.execute)


if __name__=='__main__':
    main()
