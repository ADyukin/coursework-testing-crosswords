"""Подставить проверенные результаты ветки Б в раздел 5 пояснительной записки."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt


ROOT = Path(__file__).resolve().parents[1]
spec = spec_from_file_location('solving_analysis', ROOT / 'code/06_analyze_solving.py')
analysis = module_from_spec(spec)
spec.loader.exec_module(analysis)

HEADERS = ['Группа', 'Уровень 1', 'Уровень 2', 'Прирост', 'Доля альтернатив']
WIDTHS = [4.5, 3.2, 3.2, 2.0, 3.6]


def load_completed():
    if not analysis.solving.CSV_PATH.is_file() or not analysis.REVIEW_PATH.is_file():
        return None
    _, cards, authors, reference, rows = analysis.load_experiment()
    data = analysis.write_results()
    records = analysis.solving.read_jsonl(analysis.solving.JOURNAL)
    providers = {
        model_name: ', '.join(sorted({row['provider'] for row in records if row['model'] == model_name}))
        for model_name in data['model_versions']
    }
    return data, cards, authors, reference, providers


def summary(data):
    results = data['by_model'][analysis.ALL_MODELS]
    return (
        f"В ветке Б на первом уровне разгадано {analysis.proportion(results['level_1'])}, "
        f"на втором — {analysis.proportion(results['level_2'])}. "
        f"Изменение доли составило {analysis.change(results['gain'])}."
    )


def add_section(completed, heading, body, table, image):
    data, cards, authors, reference, providers = completed
    heading('5 Ветка Б', 'chapter5', page=True)
    body('Разгадывание обучающих кроссвордов моделями LLM')
    heading('5.1 Распределение когнем и уровни подсказок', 'sec5_1', level=2)
    body('Согласно методике [1, с. 14–16], три модели из ветки А получили непересекающиеся наборы когнем. '
         'Модели 1 назначены ID 1, 4, …, 49, модели 2 — ID 2, 5, …, 50, модели 3 — ID 3, 6, …, 48. '
         'Каждая модель отвечала на закрепленные за ней вопросы на обоих уровнях подсказок.')
    table('Таблица 5.1 — Модели и распределение запросов',
          ['Модель', 'Версия в ответе API', 'Сервис', 'Когнемы', 'Запросы'],
          [[model, ', '.join(versions), providers[model],
            data['by_model'][model]['level_1']['total'],
            data['by_model'][model]['alternatives']['total']]
           for model, versions in data['model_versions'].items()],
          [3.8, 5.9, 2.8, 2.0, 2.0])
    body('Вызовы выполнены в следующие даты по московскому времени — '
         + ', '.join(data['run_dates']) + '. Параметры генерации оставлены по умолчанию. '
         'В каждом обращении передавали одну когнему без истории. На уровне 1 передавали только уточненный вопрос, '
         'на уровне 2 добавляли длину слова и буквы на пересечениях. '
         'Маску вычисляли по координатам в 04_crosswords.json.')
    if 'OVHcloud' in providers.values():
        body('Модели GPT-OSS в ветке А запускались через Groq, в ветке Б — через анонимный API OVHcloud. '
             'В разных сервисах могут различаться конфигурации инференса и параметры по умолчанию. '
             'Оба уровня для каждой когнемы выполнены в одном сервисе, поэтому сравнение уровней внутри ветки сохраняет одинаковые условия.')
    if 'OpenRouter' in providers.values():
        body('Nemotron 3 Ultra в ветке А запускалась через Kilo Gateway. Для ветки Б использована бесплатная версия '
             'этой модели через OpenRouter после сбоев Kilo. Сервис и идентификатор версии совпадают у обоих уровней каждой когнемы.')
    heading('5.2 Влияние подсказок', 'sec5_2', level=2)
    body(summary(data))
    body('Доля альтернатив учитывает ответы, где слово-знак присутствует только среди дополнительных вариантов. '
         'Знаменатель этой доли включает ответы обоих уровней. В скобках указаны число попаданий и размер выборки.')
    table('Таблица 5.2 — Разгадываемость и доля альтернатив',
          HEADERS, analysis.table_rows(data['by_model']), WIDTHS)
    image(ROOT / 'figures' / analysis.FIGURES[0], 'Рисунок 5.1 — Разгадываемость по уровням подсказок')
    same = data['transitions']
    body(f"После добавления букв {same['0→1']} ответов изменились с неверных на верные, "
         f"{same['1→0']} — с верных на неверные. Маске соответствует "
         f"{analysis.proportion(data['mask_matches'])} ответов уровня 2. "
         f"В {data['missing_answer_lines']} ответах основное слово отсутствует.")
    heading('5.3 Разгадываемость по видам когнем', 'sec5_3', level=2)
    body('Вид когнемы определяли по эталону задания 5. Карточки, по которым авторы разошлись, '
         'учтены в группе «расхождение». Прочерк при нулевом размере группы означает, что доля не определяется.')
    image(ROOT / 'figures' / analysis.FIGURES[1], 'Рисунок 5.2 — Разгадываемость по видам когнем')
    present = {kind: group for kind, group in data['by_kind'].items()
               if kind != 'расхождение' and group['level_1']['total']}
    if present:
        for level in ('level_1', 'level_2'):
            minimum = min(group[level]['value'] for group in present.values())
            weakest = [f"«{kind}» ({analysis.proportion(group[level])})"
                       for kind, group in present.items() if group[level]['value'] == minimum]
            body(f"На уровне {level[-1]} наименьшая доля среди представленных видов получилась для "
                 + ', '.join(weakest) + '.')
        maximum = max(group['gain'] for group in present.values())
        strongest_gain = [f"«{kind}» ({analysis.change(group['gain'])})" for kind, group in present.items()
                          if group['gain'] == maximum]
        body('Наибольшее изменение доли между уровнями среди представленных видов получено для '
             + ', '.join(strongest_gain) + '.')
    completeness = data['by_completeness']
    body('Прирост для полных когнем составил '
         + analysis.change(completeness['полная']['gain']) + ' ('
         + str(completeness['полная']['level_1']['total']) + ' когнем), для неполных — '
         + analysis.change(completeness['неполная']['gain']) + ' ('
         + str(completeness['неполная']['level_1']['total']) + ' когнем). '
         'Состав эталона ограничивает выводы о том, компенсируют ли буквы неполноту знания.')
    table('Таблица 5.3 — Разгадываемость по функции и происхождению вопроса',
          HEADERS, analysis.table_rows({**data['function'], **data['clue_origin']}), WIDTHS)
    if not data['clue_origin']['с помощью LLM']['level_1']['total']:
        body('По исходной картотеке все вопросы помечены как составленные самостоятельно. '
             'Из-за отсутствия второй группы сравнение по происхождению вопроса невозможно.')
    heading('5.4 Разбор отдельных ответов моделей', 'sec5_4', level=2)
    body('В эталоне одна неоднозначная когнема. Для разбора использованы ее ответы на обоих уровнях '
         'и ответы по карточкам, отмеченным как неполные. Для дополнения указано, чьи оценки подтверждают неполноту.')
    for example in data['reviews']:
        row = example['row']
        idx = row['cogneme_id']
        card = cards[idx]
        record_kind = reference.get(idx, 'расхождение')
        case = body(f"{card['word']} ({row['task_id']}) — {row['model']}, уровень {row['hint_level']}. "
                    f"Вид по эталону — {record_kind}. {example['selection'].capitalize()}.")
        case.paragraph_format.space_before = Pt(5)
        case.paragraph_format.keep_with_next = True
        if idx not in reference:
            labels = body(f"Оценки соавторов — {authors[0][idx]['kind']} и {authors[1][idx]['kind']}.")
            labels.paragraph_format.keep_with_next = True
        formula = body(f"Формула смысла — «{card['clue']}».")
        formula.paragraph_format.keep_with_next = True
        quotation = body(row['raw_answer'] or 'В текстовом поле ответа нет содержимого.')
        quotation.alignment = WD_ALIGN_PARAGRAPH.LEFT
        quotation.paragraph_format.left_indent = Cm(0.5)
        quotation.paragraph_format.first_line_indent = Cm(0)
        quotation.paragraph_format.keep_together = True
        body(example['observation'])
    heading('5.5 Выводы', 'sec5_5', level=2)
    body(summary(data) + ' Результаты отдельных моделей предварительные, поскольку у каждой 16–17 слов '
         'и наборы вопросов различаются.')
    body(data['qualitative_conclusion'])
    body('По реакции на неизученное знание вывод сделать невозможно, поскольку в авторском эталоне таких карточек нет.')
