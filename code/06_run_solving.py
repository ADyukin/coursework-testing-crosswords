"""Подготовить запросы ветки Б, собрать ответы и экспортировать CSV."""

import argparse
import csv
import hashlib
import importlib.util
import json
import os
import re
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from getpass import getpass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
JOURNAL = ROOT / 'data/06_solving_responses.jsonl'
CSV_PATH = ROOT / 'data/06_llm_solving.csv'
REQUESTS = ROOT / 'code/06_requests.jsonl'
MOSCOW = timezone(timedelta(hours=3))
ENDPOINTS = {
    'Groq': 'https://api.groq.com/openai/v1/chat/completions',
    'Kilo Gateway': 'https://ai-gateway.kilo.ai/api/v1/chat/completions',
    'OVHcloud': 'https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions',
    'OpenRouter': 'https://openrouter.ai/api/v1/chat/completions',
}
OVH_MODELS = {
    'openai/gpt-oss-120b': 'gpt-oss-120b',
    'openai/gpt-oss-20b': 'gpt-oss-20b',
}
FIELDS = [
    'task_id', 'cogneme_id', 'crossword_no', 'hint_level',
    'model', 'model_version', 'run_date', 'raw_answer', 'answer_word',
    'alternatives', 'exact_match', 'alt_match', 'mask_ok',
]
RESPONSE_LINES = {
    'answer': 'Ответ',
    'alternatives': 'Другие возможные ответы',
    'explanation': 'Пояснение',
}


def project_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'code' / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def read_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def atomic_write(path, content):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_bytes(content)
    tmp.replace(path)


def prompt_hash(prompt):
    return hashlib.sha256(prompt.encode('utf-8')).hexdigest()


def canonical_model(model_version):
    return model_version.removeprefix('openai/').removesuffix(':free')


def build_requests():
    grid = project_module('crossword_grid', '04_build_crosswords.py')
    catalogue = read_json(ROOT / 'data/02_cognemes.json')
    words = {card['cogneme_id']: card['word'] for card in catalogue['cognemes']}
    layout = read_json(ROOT / 'data/04_crosswords.json')
    grid.validate(layout, words)
    if [cw['crossword_no'] for cw in layout['crosswords']] != list(range(1, 6)):
        raise ValueError('Ожидались пять кроссвордов с номерами от 1 до 5')

    models = read_json(ROOT / 'report/05_experiment_manifest.json')['models']
    if len(models) != 3 or len({model['id'] for model in models}) != 3:
        raise ValueError('В манифесте задания 5 должны быть закреплены три модели')
    with (ROOT / 'data/05_llm_classification.csv').open(encoding='utf-8-sig', newline='') as source:
        branch_a_models = {(row['model'], canonical_model(row['model_version']))
                           for row in csv.DictReader(source, delimiter=';')}
    if branch_a_models != {(model['name'], canonical_model(model['id'])) for model in models}:
        raise ValueError('Модели в манифесте и результатах задания 5 различаются')

    template = (ROOT / 'code/instruction_B.txt').read_text(encoding='utf-8-sig')
    no_hint = ''.join(
        line for line in template.splitlines(keepends=True)
        if not line.startswith(('Число букв:', 'Известные буквы:'))
    )
    locations = {}
    for crossword in layout['crosswords']:
        board = grid.board(crossword['entries'], words)
        for entry in crossword['entries']:
            mask = ' '.join(
                letter if len(board[row, col][1]) == 2 else '_'
                for row, col, letter in grid.cells(entry, words)
            )
            locations[entry['cogneme_id']] = (crossword['crossword_no'], mask)

    requests = []
    for card in sorted(catalogue['cognemes'], key=lambda item: item['cogneme_id']):
        idx = card['cogneme_id']
        crossword_no, mask = locations[idx]
        model = models[(idx - 1) % 3]
        for level, instruction in enumerate((no_hint, template), 1):
            prompt = instruction.format(
                discipline=catalogue['discipline'], clue=card['clue'],
                letters=len(words[idx]), mask=mask,
            )
            requests.append({
                'task_id': f'B_{idx:02d}_{level}', 'cogneme_id': idx,
                'crossword_no': crossword_no, 'hint_level': level,
                'model': model['name'], 'requested_model_id': model['id'],
                'provider': model['provider'], 'prompt': prompt,
                'mask': mask if level == 2 else '',
            })
    return models, requests


def response_fields(text):
    values = {}
    for field, label in RESPONSE_LINES.items():
        match = re.search(rf'^\s*{label}[ \t]*:[ \t]*([^\r\n]*)', text, flags=re.MULTILINE | re.IGNORECASE)
        values[field] = match[1].strip() if match else ''
    return values


def normalize(word):
    return ''.join(
        char for char in word.upper().replace('Ё', 'Е')
        if not char.isspace() and not unicodedata.category(char).startswith('P')
    )


def parse_response(raw_answer, word, mask):
    fields = response_fields(raw_answer)
    answer = normalize(fields['answer'])
    word = normalize(word)
    alternatives = [normalize(item) for item in fields['alternatives'].split(',')]
    alternatives = [item for item in alternatives if item and item != 'НЕТ']
    mask_letters = mask.split()
    mask_ok = len(answer) == len(mask_letters) and all(
        shown == '_' or char == normalize(shown) for char, shown in zip(answer, mask_letters)
    )
    return {
        'answer_word': answer, 'alternatives': ', '.join(alternatives),
        'exact_match': 'да' if answer == word else 'нет',
        'alt_match': 'да' if word in alternatives else 'нет',
        'mask_ok': ('да' if mask_ok else 'нет') if mask else '',
    }


def load_records(requests):
    by_id = {task['task_id']: task for task in requests}
    records = {}
    for record in read_jsonl(JOURNAL):
        task_id = record['task_id']
        task = by_id.get(task_id)
        if task is None or task_id in records:
            raise ValueError(f'Неизвестный или повторный ответ в журнале {task_id}')
        metadata = ('model', 'requested_model_id')
        route = record['provider'], record['api_model_id']
        allowed = [(task['provider'], task['requested_model_id'])]
        if task['requested_model_id'] in OVH_MODELS:
            allowed.append(('OVHcloud', OVH_MODELS[task['requested_model_id']]))
        elif task['provider'] == 'Kilo Gateway':
            allowed.append(('OpenRouter', task['requested_model_id']))
        if (any(record[key] != task[key] for key in metadata)
                or route not in allowed
                or canonical_model(record['model_version']) != canonical_model(task['requested_model_id'])
                or record['prompt_sha256'] != prompt_hash(task['prompt'])):
            raise ValueError(f'Запрос {task_id} изменился после получения ответа')
        records[task_id] = record
    return records


def write_solving_csv(path, requests, records):
    catalogue = read_json(ROOT / 'data/02_cognemes.json')
    words = {card['cogneme_id']: card['word'] for card in catalogue['cognemes']}
    tmp = path.with_suffix('.csv.tmp')
    with tmp.open('w', encoding='utf-8-sig', newline='') as out:
        writer = csv.DictWriter(out, fieldnames=FIELDS, delimiter=';')
        writer.writeheader()
        for task in requests:
            record = records[task['task_id']]
            row = {key: task[key] for key in FIELDS[:5]}
            row.update({key: record[key] for key in ('model_version', 'run_date', 'raw_answer')})
            row.update(parse_response(record['raw_answer'], words[task['cogneme_id']], task['mask']))
            writer.writerow(row)
    tmp.replace(path)


def export_csv(requests, records):
    if len(records) == len(requests):
        write_solving_csv(CSV_PATH, requests, records)


def stream_completion(response):
    parts = []
    model_version = response_id = finish_reason = None
    for line in response:
        if not line.startswith(b'data:'):
            continue
        data = line[5:].strip()
        if data == b'[DONE]':
            break
        chunk = json.loads(data)
        if 'error' in chunk:
            error = chunk['error']
            details = error.get('message', '') if isinstance(error, dict) else str(error)
            raise ValueError('Ошибка в потоке API. ' + details[:450])
        model_version = chunk.get('model') or model_version
        response_id = chunk.get('id') or response_id
        for choice in chunk.get('choices', []):
            part = choice.get('delta', {}).get('content')
            if isinstance(part, str):
                parts.append(part)
            finish_reason = choice.get('finish_reason') or finish_reason
    if not finish_reason:
        raise ValueError('Поток API завершился до сообщения об окончании ответа')
    return {
        'model': model_version, 'id': response_id,
        'choices': [{'message': {'content': ''.join(parts)}, 'finish_reason': finish_reason}],
        'stream': True,
    }


def get_completion(task, model, key):
    headers = {'Content-Type': 'application/json', 'User-Agent': 'coursework-testing/1.0'}
    if model['provider'] in ('Groq', 'OpenRouter'):
        headers['Authorization'] = f'Bearer {key}'
    payload = {
        'model': model['api_model_id'],
        'messages': [{'role': 'user', 'content': task['prompt']}],
    }
    if model['provider'] in ('Kilo Gateway', 'OpenRouter'):
        payload['stream'] = True
    request = Request(
        ENDPOINTS[model['provider']], data=json.dumps(payload, ensure_ascii=False).encode(),
        headers=headers, method='POST',
    )
    for attempt in range(3):
        started = datetime.now(MOSCOW)
        monotonic_start = time.monotonic()
        try:
            with urlopen(request, timeout=240) as response:
                streaming = response.headers.get_content_type() == 'text/event-stream'
                body = stream_completion(response) if streaming else json.load(response)
            if not body.get('choices'):
                error = body.get('error') or {}
                details = error.get('message', '') if isinstance(error, dict) else str(error)
                raise ValueError('Ответ API без choices. ' + details[:450])
            choice = body['choices'][0]
            raw = choice['message'].get('content')
            model_version = body.get('model') or model['api_model_id']
            if canonical_model(model_version) != canonical_model(task['requested_model_id']):
                raise ValueError(f'API вернул другую модель: {model_version}')
            record = {
                **{field: task[field] for field in ('task_id', 'model', 'requested_model_id')},
                'provider': model['provider'], 'api_model_id': model['api_model_id'],
                'model_version': model_version,
                'run_date': started.date().isoformat(), 'request_at': started.isoformat(),
                'prompt_sha256': prompt_hash(task['prompt']),
                'raw_answer': raw if isinstance(raw, str) else '',
                'provider_response': body,
            }
            return record, monotonic_start
        except HTTPError as error:
            if error.code != 429 or attempt == 2:
                raise
            try:
                wait = float(error.headers.get('Retry-After', '60'))
            except ValueError:
                wait = 60
            if wait > 300:
                raise
            wait = max(model['gap'], wait)
            print(f"{task['task_id']} — HTTP 429, повтор через {wait:.0f} c", flush=True)
            time.sleep(wait)


def collect_model(model, requests, key, save):
    last_start = float('-inf')
    for task in requests:
        time.sleep(max(0, last_start + model['gap'] - time.monotonic()))
        try:
            record, last_start = get_completion(task, model, key)
        except HTTPError as error:
            retry_after = error.headers.get('Retry-After', '—')
            message = f"{task['task_id']} ({model['name']}) — HTTP {error.code} {error.reason}, Retry-After: {retry_after}"
            if model['provider'] not in ('Groq', 'OpenRouter'):
                details = error.read(450).decode('utf-8', errors='replace').strip()
                message += f" — {details}"
            return message
        except (URLError, OSError, ValueError, KeyError, IndexError) as error:
            return f"{task['task_id']} ({model['name']}) — {type(error).__name__}: {error}"
        save(record)
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--prepare-only', action='store_true')
    mode.add_argument('--export-only', action='store_true')
    mode.add_argument('--export-partial', action='store_true', help='Экспортировать имеющиеся ответы в report')
    parser.add_argument('--provider', choices=['all', 'gpt-oss', 'kilo'], default='all')
    parser.add_argument('--gpt-oss-provider', choices=['groq', 'ovh'], default='groq')
    parser.add_argument('--nemotron-provider', choices=['kilo', 'openrouter'], default='kilo')
    parser.add_argument('--start-with', help='Начать очередь с указанного task_id после технического сбоя')
    key_input = parser.add_mutually_exclusive_group()
    key_input.add_argument('--groq-key-file', type=Path)
    key_input.add_argument('--prompt-groq-key', action='store_true')
    nemotron_key_input = parser.add_mutually_exclusive_group()
    nemotron_key_input.add_argument('--openrouter-key-file', type=Path)
    nemotron_key_input.add_argument('--prompt-openrouter-key', action='store_true')
    args = parser.parse_args()

    models, requests = build_requests()
    if args.start_with and not any(task['task_id'] == args.start_with for task in requests):
        parser.error('Неизвестный task_id в --start-with')
    if args.prepare_only:
        load_records(requests)
        atomic_write(REQUESTS, ''.join(json.dumps(task, ensure_ascii=False) + '\n' for task in requests).encode())
        print(f'Подготовлено запросов: {len(requests)}')
        return
    lock_path = JOURNAL.with_suffix('.lock.tmp')
    try:
        lock_path.touch(exist_ok=False)
    except FileExistsError:
        parser.exit(1, 'Журнал уже открыт сборщиком. Проверьте, завершился ли другой процесс.\n')
    try:
        records = load_records(requests)
        if args.export_only:
            export_csv(requests, records)
            return 0 if len(records) == len(requests) else 1
        if args.export_partial:
            if not records:
                parser.exit(1, 'Журнал пока пуст.\n')
            available = [task for task in requests if task['task_id'] in records]
            write_solving_csv(ROOT / 'report/06_partial_solving.csv', available, records)
            print(f'Экспортировано {len(available)} из {len(requests)} ответов в report/06_partial_solving.csv')
            return 0

        groq_key = (args.groq_key_file.read_text(encoding='utf-8-sig').strip() if args.groq_key_file
                    else os.environ.get('GROQ_API_KEY', '').strip())
        if args.prompt_groq_key:
            groq_key = getpass('Groq API key (hidden input): ').strip()
        openrouter_key = (args.openrouter_key_file.read_text(encoding='utf-8-sig').strip() if args.openrouter_key_file
                          else os.environ.get('OPENROUTER_API_KEY', '').strip())
        if args.prompt_openrouter_key:
            openrouter_key = getpass('OpenRouter API key (hidden input): ').strip()
        keys = {'Groq': groq_key, 'OpenRouter': openrouter_key}
        lock = threading.Lock()

        def save(record):
            with lock, JOURNAL.open('a', encoding='utf-8') as out:
                out.write(json.dumps(record, ensure_ascii=False) + '\n')
                out.flush()
                os.fsync(out.fileno())
                records[record['task_id']] = record
                print(f"{len(records)}/{len(requests)} — {record['task_id']} — {record['model']}", flush=True)

        work = []
        for entry in models:
            model = {**entry, 'api_model_id': entry['id']}
            family = 'gpt-oss' if model['provider'] == 'Groq' else 'kilo'
            if args.provider not in ('all', family):
                continue
            pending = [task for task in requests if task['model'] == model['name'] and task['task_id'] not in records]
            if not pending:
                continue
            start = next((i for i, task in enumerate(pending) if task['task_id'] == args.start_with), 0)
            pending = pending[start:] + pending[:start]
            if family == 'gpt-oss' and args.gpt_oss_provider == 'ovh':
                model.update(provider='OVHcloud', api_model_id=OVH_MODELS[entry['id']], gap=31)
            if family == 'kilo' and args.nemotron_provider == 'openrouter':
                model.update(provider='OpenRouter', gap=6)
            previous = {record['provider'] for record in records.values() if record['model'] == model['name']}
            if previous - {model['provider']}:
                parser.exit(1, f"{model['name']} — продолжите сбор через {', '.join(previous)}\n")
            key = keys.get(model['provider'])
            if model['provider'] in keys and not key:
                print(f"{model['name']} — нужен ключ {model['provider']}", flush=True)
                continue
            work.append((model, pending, key))
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs = [pool.submit(collect_model, model, pending, key, save) for model, pending, key in work]
            for job in jobs:
                if error := job.result():
                    print(error, flush=True)
        export_csv(requests, records)
        print(f'Ответов в журнале: {len(records)}/{len(requests)}', flush=True)
        return 0 if len(records) == len(requests) else 1
    finally:
        lock_path.unlink()


if __name__ == '__main__':
    raise SystemExit(main())
