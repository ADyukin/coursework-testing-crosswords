"""Подготовка описания и проверка публикуемых файлов. Ключи не читаются и не выводятся."""
import hashlib
import argparse
import importlib.metadata
import json
import re
import shutil
from pathlib import Path
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
README='''# Когнитивный эксперимент по основам тестирования

Курсовой проект по дисциплине «Обработка естественного языка и машинный анализ». Предметная область — «Основы тестирования». Авторы: Дюкин А. В. и Бакулин И., группа 231-329.

## Основные результаты

- [Единая пояснительная записка по заданиям 1–5 в Word](report/07_explanatory_note.docx).
- [Пять кроссвордов без ответов и с ответами](data/04_crosswords.pdf), десять страниц A4.
- [Картотека 50 когнем](data/02_cognemes.json) и [координаты сеток](data/04_crosswords.json).
- Независимые разметки: [Дюкин](data/03_annotations_1.csv), [Бакулин](data/03_annotations_2.csv).
- [900 исходных ответов выбранных моделей в CSV](data/05_llm_classification.csv).
- [Выполненный Jupyter-ноутбук](code/05_analysis.ipynb), [показатели и разбор ошибок](report/05_models_analysis.md).
- [Независимая проверка требований задания 5](report/05_requirements_audit.md).

## Состав

```text
data/       картотека, разметки, кроссворды и исходные ответы моделей
code/       программы, инструкции A1/A2 и ноутбук
figures/    рисунки расчетов, сетки и геометрия верстки
report/     пояснительная записка, отдельные отчеты, результаты и аудиты
README.md   описание проекта
requirements.txt  Python-зависимости
```

История подготовки и редакторских проверок сохранена в отдельных отчетах. Некоторые ранние отчеты отражают состояние до завершения следующих заданий; актуальное описание результата находится в единой ПЗ и этом README.

Исходные методические рекомендации, презентация и архив примера сохранены в `report/source_materials/`. Оригиналы двух авторских таблиц — в `data/source_annotations/`. Они скопированы без изменения байтов; контрольные суммы указаны в `report/07_source_manifest.json`.

## Эксперимент задания 5

| Модель | Фиксированный ID | Сервис | Ответов |
|---|---|---|---:|
| GPT-OSS 120B | `openai/gpt-oss-120b` | Groq | 300 |
| GPT-OSS 20B | `openai/gpt-oss-20b` | Groq | 300 |
| Nemotron 3 Ultra | `nvidia/nemotron-3-ultra-550b-a55b:free` | Kilo Gateway | 300 |

Даты разметки авторов — 6 декабря 2026 года. Даты обращений к моделям — 6–7 декабря 2026 года. В каждом запросе одна целевая когнема, без истории; генерационные параметры по умолчанию. Две инструкции × 50 когнем × 3 модели × 3 запуска = 900 ответов. 856 ответов разобраны, 44 ошибки формата сохранены без исправлений. Ответ кандидата ALLaM остается в исходном журнале проверки, но не входит в итоговый CSV.

Эталон содержит 13 когнем. Формально лучшая инструкция — A2: средняя каппа вида 0 против −0.0204 у A1. Все модели при A2 относят весь эталон к одному виду, поэтому 92.3% совпадений не свидетельствуют о надежном различении пяти видов.

## Воспроизведение расчетов и документов

Python 3.11 или новее. Зависимости указаны в `requirements.txt`. Программы ниже используют сохраненные данные и не вызывают API:

```bash
python -m pip install -r requirements.txt
python code/05_analyze_models.py
python code/05_build_notebook.py --execute
python code/07_build_pz.py --page-map report/07_pz_pages.json
```

Сборка графики и Word-документов проверена на macOS. При переносе на другую ОС требуется адаптировать пути к шрифтам Arial и Times New Roman. Для отдельной проверки рендера DOCX нужен LibreOffice. Содержание Word содержит поля PAGEREF: при существенной правке обновите поля документа.

Программа `05_run_experiment.py` относится к сбору новых ответов, а не к пересчету имеющихся результатов. Ее запуск для готового набора не нужен. Ключи не входят в репозиторий; доступ к API задается локально через `--key-file`. Контрольные суммы исходных входов — `report/05_input_hashes.json`.

## Известные ограничения

- Задание 6, доклад и презентация не выполнялись; записка охватывает задания 1–5.
- Девять случаев итоговых ошибок затрагивают только четыре различные эталонные когнемы при требовании минимум пяти. Все реальные случаи разобраны; это требует решения преподавателя.
- Эталон мал и несбалансирован: 12 полных однозначных когнем и одна неполная неоднозначная.
- Самостоятельное контрольное разгадывание пустых кроссвордов авторами пока не подтверждено.
- Значения `clue_origin` сохранены по указанию автора. История подготовки включает участие ассистента в формулах и предварительной оценке `function`; независимая проверка этих предварительных оценок обоими авторами не подтверждена. Данные ретроспективно не менялись.
- Отчество Бакулина Ильи не сообщено; в документах использованы только известные имя и инициал.

## Источники и макеты

[Материалы курса СДО](report/01_materials.md), [основания карточек](report/02_review.csv). СДО требует авторизации. Печатный PDF проверен по координатам; [редактируемые макеты Figma](https://www.figma.com/design/2AmLjElzydkhfTEuguWv1E/Sportlink?node-id=1371-2).
'''
IGNORE='''__pycache__/
*.py[cod]
.DS_Store
.venv/
venv/
node_modules/
.ipynb_checkpoints/
.env
.env.*
*.key
*.pem
*.p12
*.pfx
*.token
credentials*.json
*.tmp
*.log
~$*
'''


def excluded(path):
    return any(x in ['.git','__pycache__','.venv','venv','node_modules','.ipynb_checkpoints'] for x in path.parts) or path.name=='.DS_Store' or path.suffix in ['.pyc','.key','.pem','.p12','.pfx','.token','.tmp','.log'] or path.name.startswith(('.env','~$','credentials'))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--include-local-sources',action='store_true');args=parser.parse_args()
    if args.include_local_sources:
        downloads=Path.home()/'Downloads'
        inputs=[(downloads/'Комплект_КП_2026-1.zip','report/source_materials/Комплект_КП_2026-1.zip'),
                (downloads/'Методические_рекомендации_КП_2026.pdf','report/source_materials/Методические_рекомендации_КП_2026.pdf'),
                (downloads/'kursovoy_krossvord.pdf','report/source_materials/kursovoy_krossvord.pdf'),
                (downloads/'Telegram Desktop/когнемы дюкин.csv','data/source_annotations/когнемы дюкин.csv'),
                (downloads/'Telegram Desktop/когнемы бакулин.csv','data/source_annotations/когнемы бакулин.csv')]
        manifest=[]
        for source,relative in inputs:
            target=ROOT/relative;target.parent.mkdir(parents=True,exist_ok=True)
            sha=hashlib.sha256(source.read_bytes()).hexdigest()
            if target.exists():assert hashlib.sha256(target.read_bytes()).hexdigest()==sha,relative
            else:shutil.copy2(source,target)
            assert hashlib.sha256(target.read_bytes()).hexdigest()==sha
            manifest.append(dict(original_name=source.name,file=relative,sha256=sha,bytes=target.stat().st_size))
        (ROOT/'report/07_source_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    (ROOT/'README.md').write_text(README)
    (ROOT/'.gitignore').write_text(IGNORE)
    packages=['Pillow','pandas','python-docx','pypdf','reportlab']
    (ROOT/'requirements.txt').write_text('\n'.join(p+'=='+importlib.metadata.version(p) for p in packages)+'\n')
    for name,sha in json.loads((ROOT/'report/05_input_hashes.json').read_text()).items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==sha,name
    patterns=[r'gsk_[A-Za-z0-9_-]{20,}',r'gh[pousr]_[A-Za-z0-9_]{20,}',r'github_pat_[A-Za-z0-9_]{20,}',r'sk-(?:proj-|or-v1-)?[A-Za-z0-9_-]{20,}',r'AIza[A-Za-z0-9_-]{25,}',r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----']
    regex=re.compile('|'.join(patterns))
    matches=[];files=[]
    for path in ROOT.rglob('*'):
        rel=path.relative_to(ROOT)
        if not path.is_file() or excluded(rel):continue
        files.append(rel.as_posix())
        if path.suffix in ['.docx','.zip']:
            with ZipFile(path) as archive:
                texts=[archive.read(name).decode('utf-8',errors='replace') for name in archive.namelist() if not name.endswith('/') and (path.suffix=='.zip' or name.endswith('.xml'))]
        else:texts=[path.read_bytes().decode('utf-8',errors='replace')]
        if any(regex.search(t) for t in texts):matches.append(rel.as_posix())
    result=dict(target='ADyukin/coursework-testing-crosswords',visibility='private',file_count=len(files),
                total_bytes=sum((ROOT/p).stat().st_size for p in files),secret_match_paths=matches,frozen_input_hashes_valid=True)
    (ROOT/'report/07_repository_check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False))
    if matches:raise SystemExit('Обнаружены потенциальные секреты; значения не выводились. Публикация остановлена.')


if __name__=='__main__':main()
