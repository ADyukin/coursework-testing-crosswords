"""Рассчитать результаты ветки Б по 100 сохраненным ответам без вызовов API."""

import csv
import json
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from importlib.util import module_from_spec, spec_from_file_location


ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location('solving', ROOT / 'code/06_run_solving.py')
solving = module_from_spec(spec)
spec.loader.exec_module(solving)
human = solving.project_module('human', '05_human_agreement.py')
KINDS = [*human.KINDS, 'расхождение']
ALL_MODELS = 'Все модели'
FIGURES = ('06_solved_by_level.png', '06_solved_by_kind.png')
REVIEW_PATH = ROOT / 'report/06_answer_review.json'


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as source:
        return list(csv.DictReader(source, delimiter=';'))


def load_experiment():
    models, requests = solving.build_requests()
    records = solving.load_records(requests)
    if len(records) != len(requests):
        raise ValueError(f'В журнале {len(records)} из {len(requests)} ответов. Расчеты требуют все 100.')
    cards = {card['cogneme_id']: card for card in solving.read_json(ROOT / 'data/02_cognemes.json')['cognemes']}
    authors = [human.read_annotations(ROOT / f'data/03_annotations_{number}.csv') for number in (1, 2)]
    reference = {
        int(row['cogneme_id']): row['kind']
        for row in read_csv(ROOT / 'report/05_reference.csv')
    }
    expected = {idx: authors[0][idx]['kind'] for idx in cards if authors[0][idx]['kind'] == authors[1][idx]['kind']}
    if reference != expected:
        raise ValueError('Эталон задания 5 не совпадает с исходными разметками')

    rows = read_csv(solving.CSV_PATH)
    if len(rows) != len(requests) or list(rows[0]) != solving.FIELDS:
        raise ValueError('Файл 06_llm_solving.csv должен содержать 100 строк и 13 заданных столбцов')
    for row, task in zip(rows, requests):
        idx = task['cogneme_id']
        record = records[task['task_id']]
        parsed = solving.parse_response(record['raw_answer'], cards[idx]['word'], task['mask'])
        expected = {name: str(task[name]) for name in solving.FIELDS[:5]}
        expected.update({name: record[name] for name in ('model_version', 'run_date', 'raw_answer')})
        expected.update(parsed)
        if row != expected:
            raise ValueError(f"CSV и исходный журнал расходятся для {task['task_id']}")
        row['cogneme_id'] = idx
        row['hint_level'] = task['hint_level']
    return models, cards, authors, reference, rows


def fraction(count, total):
    return {'correct': count, 'total': total, 'value': count / total if total else None}


def summarize(rows):
    result = {}
    for level in (1, 2):
        subset = [row for row in rows if row['hint_level'] == level]
        result[f'level_{level}'] = fraction(sum(row['exact_match'] == 'да' for row in subset), len(subset))
    low, high = (result[f'level_{level}']['value'] for level in (1, 2))
    result['gain'] = high - low if low is not None and high is not None else None
    result['alternatives'] = fraction(
        sum(row['exact_match'] == 'нет' and row['alt_match'] == 'да' for row in rows), len(rows)
    )
    return result


def calculate(models, cards, reference, rows):
    by_model = {model['name']: summarize([row for row in rows if row['model'] == model['name']]) for model in models}
    by_model[ALL_MODELS] = summarize(rows)
    by_kind = {kind: summarize([row for row in rows if reference.get(row['cogneme_id'], 'расхождение') == kind])
               for kind in KINDS}
    by_completeness = {
        completeness: summarize([
            row for row in rows if reference.get(row['cogneme_id'], '').split(' ')[0] == completeness
        ])
        for completeness in ('полная', 'неполная')
    }
    groups = {
        'function': ('общеизвестное', 'профессиональное', 'узкоспециальное'),
        'clue_origin': ('самостоятельно', 'с помощью LLM'),
    }
    breakdowns = {
        field: {value: summarize([row for row in rows if cards[row['cogneme_id']][field] == value])
                for value in options}
        for field, options in groups.items()
    }
    versions = {model['name']: sorted({row['model_version'] for row in rows if row['model'] == model['name']})
                for model in models}
    paired = {idx: tuple(row['exact_match'] == 'да' for row in rows if row['cogneme_id'] == idx) for idx in cards}
    transitions = {f'{int(before)}→{int(after)}': sum(pair == (before, after) for pair in paired.values())
                   for before, after in ((False, False), (False, True), (True, False), (True, True))}
    return {
        'by_model': by_model, 'by_kind': by_kind, 'by_completeness': by_completeness,
        **breakdowns, 'model_versions': versions, 'transitions': transitions,
        'run_dates': sorted({row['run_date'] for row in rows}),
        'missing_answer_lines': sum(not row['answer_word'] for row in rows),
        'mask_matches': fraction(sum(row['mask_ok'] == 'да' for row in rows), len(cards)),
    }


def proportion(metric):
    if not metric['total']:
        return '— (0)'
    return f"{metric['value']:.3f} ({metric['correct']} из {metric['total']})"


def change(value):
    return '—' if value is None else f'{value:+.3f}'


def table_rows(groups):
    return [
        [name, proportion(group['level_1']), proportion(group['level_2']),
         change(group['gain']), proportion(group['alternatives'])]
        for name, group in groups.items()
    ]


def font(size, bold=False):
    windows = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
    candidates = [
        windows / ('arialbd.ttf' if bold else 'arial.ttf'),
        Path('/System/Library/Fonts/Supplemental') / ('Arial Bold.ttf' if bold else 'Arial.ttf'),
        Path('/usr/share/fonts/truetype/dejavu') / ('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'),
    ]
    for path in candidates:
        if path.is_file():
            return ImageFont.truetype(str(path), size)
    raise OSError('Для графиков требуется Arial или DejaVu Sans с поддержкой кириллицы')


def draw_rates(groups, title, output):
    colors = ('#386C9E', '#087D70')
    width, left, right, top, row_height = 1360, 360, 1160, 158, 87
    height = top + row_height * len(groups) + 60
    image = Image.new('RGB', (width, height), 'white')
    draw = ImageDraw.Draw(image)
    small, label, title_font = font(22), font(24, True), font(31, True)
    ink, muted = '#182B42', '#4E6177'
    draw.text((34, 28), title, font=title_font, fill=ink)
    for x, color, name in zip((34, 400), colors, ('Только вопрос', 'Вопрос, длина и буквы')):
        draw.rectangle((x, 85, x + 23, 106), fill=color)
        draw.text((x + 35, 83), name, font=small, fill=ink)
    for tick in range(6):
        x = left + (right - left) * tick // 5
        draw.line((x, top - 9, x, height - 52), fill='#D5DDE6', width=2)
        draw.text((x, height - 39), f'{tick * 20}%', font=small, fill=muted, anchor='mt')
    for index, (name, group) in enumerate(groups.items()):
        y = top + index * row_height
        draw.text((34, y + 29), name, font=label, fill=ink, anchor='lm')
        for level, color in zip((1, 2), colors):
            metric = group[f'level_{level}']
            bar_top = y + (level - 1) * 31
            if metric['total']:
                bar_end = left + round((right - left) * metric['value'])
                if bar_end > left:
                    draw.rectangle((left, bar_top, bar_end, bar_top + 23), fill=color)
            else:
                bar_end = left
            draw.text((bar_end + 9, bar_top + 11), proportion(metric), font=small, fill=ink, anchor='lm')
    image.save(output)


def reviewable(rows, authors, reference):
    eligible = {}
    for row in rows:
        idx = row['cogneme_id']
        kind = reference.get(idx)
        if kind and kind.split()[1] in ('неоднозначная', 'неизученная'):
            status = 'неоднозначная или неизученная когнема эталона'
        elif all(author[idx]['completeness'] == 'неполная' for author in authors):
            status = 'неполная по обеим разметкам'
        elif any(author[idx]['completeness'] == 'неполная' for author in authors):
            status = 'неполная по одной из разметок'
        else:
            continue
        eligible[row['task_id']] = (status, row)
    return eligible


def load_review(rows, authors, reference):
    if not REVIEW_PATH.exists():
        return [], ''
    eligible = reviewable(rows, authors, reference)
    review_data = solving.read_json(REVIEW_PATH)
    reviews = review_data['cases']
    conclusion = review_data['conclusion'].strip()
    ids = {review['task_id'] for review in reviews}
    if (len(reviews) < 5 or len(ids) != len(reviews) or not ids <= eligible.keys()
            or not conclusion or any(not item['observation'].strip() for item in reviews)):
        raise ValueError('Для разбора требуется пять разных допустимых ответов с содержательными наблюдениями')
    priority = {task_id for task_id, (status, _) in eligible.items() if status.startswith('неоднозначная')}
    if len(priority & ids) < min(len(priority), 5):
        raise ValueError('Сначала необходимо разобрать ответы по неоднозначным и неизученным когнемам эталона')
    return [{
        **review, 'selection': eligible[review['task_id']][0],
        'row': eligible[review['task_id']][1],
    } for review in reviews], conclusion


def write_results():
    models, cards, authors, reference, rows = load_experiment()
    data = calculate(models, cards, reference, rows)
    reviews, conclusion = load_review(rows, authors, reference)
    data['reviews'] = reviews
    data['qualitative_conclusion'] = conclusion
    solving.atomic_write(ROOT / 'report/06_solving_results.json',
                         (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode())
    draw_rates(data['by_model'], 'Разгадываемость по уровням подсказок', ROOT / 'figures' / FIGURES[0])
    draw_rates(data['by_kind'], 'Разгадываемость по видам когнем', ROOT / 'figures' / FIGURES[1])
    return data


def main():
    results = write_results()
    for row in table_rows(results['by_model']):
        print(' | '.join(row))
    print(f"Разобрано ответов вручную: {len(results['reviews'])}")


if __name__ == '__main__':
    main()
