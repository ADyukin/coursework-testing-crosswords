"""Три закрепленные модели: отдельные запросы, журнал, продолжение без дублей."""
import argparse
import concurrent.futures
import csv
import hashlib
import http.client
import importlib.util
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('groq_runner', ROOT/'code/05_run_groq.py')
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
MODELS = [
    dict(name='GPT-OSS 120B', id='openai/gpt-oss-120b', provider='Groq', gap=15),
    dict(name='GPT-OSS 20B', id='openai/gpt-oss-20b', provider='Groq', gap=15),
    dict(name='Nemotron 3 Ultra', id='nvidia/nemotron-3-ultra-550b-a55b:free', provider='Kilo Gateway', gap=20),
]
LOCK = threading.RLock()
STOP = threading.Event()
STATUS = {}
NEXT_SLOT = {}
FAILED_MODELS = set()


def now():
    return datetime.now(ZoneInfo('Europe/Moscow')).isoformat()


def append(path, record):
    with path.open('a', encoding='utf-8') as f:
        f.write(json.dumps(record, ensure_ascii=False)+'\n')
        f.flush()
        os.fsync(f.fileno())


def selected_records():
    allowed = {m['name']: m['id'] for m in MODELS}
    result = []
    for path in [ROOT/'data/05_groq_responses.jsonl', ROOT/'data/05_kilo_responses.jsonl']:
        if path.exists():
            for line in path.read_text().splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                if r['model'] in allowed:
                    assert r['requested_model_id'] == allowed[r['model']]
                    result.append(r)
    ids = [(r['task_id'], r['model'], r['run_no']) for r in result]
    assert len(set(ids)) == len(ids), 'Повтор в исходном журнале'
    return result


def export():
    """Только выбранные модели; проверка ALLaM остается в исходном журнале."""
    records = selected_records()
    records.sort(key=lambda r: (r['instruction'], r['cogneme_id'], r['model'], r['run_no']))
    path = ROOT/'data/05_llm_classification.csv'
    temp = path.with_suffix('.csv.tmp')
    with temp.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=base.FIELDS, delimiter=';')
        writer.writeheader()
        for r in records:
            obj = base.parse_answer(r['raw_answer'])
            row = {k: r[k] for k in base.FIELDS[:7]}
            row.update(raw_answer=r['raw_answer'], parse_ok='да' if obj else 'нет')
            for dest, source in [('predicted_completeness','completeness'), ('predicted_definiteness','definiteness'), ('predicted_sense_method','sense_method'), ('rationale','rationale')]:
                row[dest] = obj[source] if obj else ''
            writer.writerow(row)
    temp.replace(path)
    state = dict(updated_at=now(), total=len(records), expected=900,
                 models={m['name']: sum(r['model']==m['name'] for r in records) for m in MODELS},
                 parse_failed=dict(Counter(r['model'] for r in records if base.parse_answer(r['raw_answer']) is None)),
                 status=dict(STATUS))
    target = ROOT/'report/05_run_status.json'
    temp = target.with_suffix('.json.tmp')
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2)+'\n')
    temp.replace(target)
    return state


def retry_seconds(message, headers):
    try:
        return max(1, float(headers.get('retry-after', '')))
    except ValueError:
        match = re.search(r'try again in\s+((?:[\d.]+\s*(?:ms|h|m|s)\s*)+)', message, re.I)
        if match:
            return max(1, sum(float(n)*{'ms':.001,'s':1,'m':60,'h':3600}[u] for n,u in re.findall(r'([\d.]+)\s*(ms|h|m|s)', match[1])))
        return 60


def worker(model, prompts, key, max_new):
    label = model['name']
    with LOCK:
        STATUS[label] = 'выполняется'
        done = {(r['task_id'],r['run_no']) for r in selected_records() if r['model']==label}
        export()
    last_start = 0
    count = 0
    retries = 0
    for p in prompts:
        for run in range(1,4):
            if (p['task_id'],run) in done:
                continue
            if STOP.is_set() or count >= max_new:
                return
            while not STOP.is_set():
                # Общий интервал для всех потоков одной модели, включая повторы сбоев.
                with LOCK:
                    scheduled=max(time.monotonic(),NEXT_SLOT.get(label,0))
                    NEXT_SLOT[label]=scheduled+model['gap']
                STOP.wait(max(0,scheduled-time.monotonic()))
                if STOP.is_set():
                    return
                with LOCK:
                    if label in FAILED_MODELS:
                        return
                headers = {'Content-Type':'application/json','User-Agent':'coursework-testing/1.0'}
                if model['provider']=='Groq':
                    headers['Authorization']='Bearer '+key
                    endpoint='https://api.groq.com/openai/v1/chat/completions'
                else:
                    endpoint='https://ai-gateway.kilo.ai/api/v1/chat/completions'
                payload={'model':model['id'],'messages':[{'role':'user','content':p['prompt']}]}
                request=urllib.request.Request(endpoint,data=json.dumps(payload,ensure_ascii=False).encode(),headers=headers,method='POST')
                stamp=now()
                last_start=time.monotonic()
                try:
                    with urllib.request.urlopen(request,timeout=240) as response:
                        body=json.load(response)
                        limits={k.lower():v for k,v in response.headers.items() if k.lower().startswith(('x-ratelimit','retry-after'))}
                except (urllib.error.URLError,TimeoutError,ValueError,http.client.HTTPException,ConnectionError) as err:
                    error=dict(task_id=p['task_id'],model=label,run_no=run,at=stamp,http_status=getattr(err,'code',None),reason_type=type(err).__name__)
                    error['reason']=str(getattr(err,'reason',err))
                    error_headers={}
                    if isinstance(err,urllib.error.HTTPError):
                        error['provider_error']=err.read().decode('utf-8',errors='replace')
                        error_headers={k.lower():v for k,v in err.headers.items()}
                    with LOCK:
                        append(ROOT/'data/05_technical_errors.jsonl',error)
                    message=error.get('provider_error','')
                    wait=retry_seconds(message,error_headers)
                    daily=bool(re.search(r'tokens per day|\bTPD\b|requests per day|\bRPD\b',message,re.I))
                    transient=(error['http_status'] in [408,500,502,503,504] or isinstance(err,(urllib.error.URLError,TimeoutError,http.client.HTTPException,ConnectionError)) and not isinstance(err,urllib.error.HTTPError))
                    if transient and retries<3:
                        retries+=1
                        with LOCK:
                            STATUS[label]=f'сетевой сбой без ответа; повтор через {10*retries} с'
                            export()
                        STOP.wait(10*retries)
                        continue
                    if error['http_status']==429 and not daily and wait<=900 and retries<30:
                        retries+=1
                        with LOCK:
                            STATUS[label]=f'технический 429; ожидание {wait:.0f} с'
                            export()
                        STOP.wait(wait+1)
                        continue
                    with LOCK:
                        FAILED_MODELS.add(label)
                        STATUS[label]='остановлено: '+('суточная квота' if daily else f'техническая ошибка {error["http_status"]}')
                        print(json.dumps(dict(model=label,status=STATUS[label],error=message[:900]),ensure_ascii=False),flush=True)
                        export()
                    return
                if not body.get('choices'):
                    with LOCK:
                        append(ROOT/'data/05_technical_errors.jsonl',dict(task_id=p['task_id'],model=label,run_no=run,at=stamp,reason_type='NoChoices',provider_response=body))
                        FAILED_MODELS.add(label)
                        STATUS[label]='остановлено: неожиданный ответ API без choices'
                        export()
                    return
                choice=body['choices'][0]
                content=choice.get('message',{}).get('content')
                raw=content if isinstance(content,str) else ''
                rec=dict(task_id=p['task_id'],cogneme_id=p['cogneme_id'],instruction=p['instruction'],model=label,
                         model_version=body.get('model',model['id']),run_no=run,run_date=stamp[:10],
                         requested_model_id=model['id'],request_at=stamp,
                         prompt_sha256=hashlib.sha256(p['prompt'].encode()).hexdigest(),raw_answer=raw,
                         provider_response=body,rate_limit_headers=limits,provider=model['provider'])
                with LOCK:
                    log='05_groq_responses.jsonl' if model['provider']=='Groq' else '05_kilo_responses.jsonl'
                    append(ROOT/'data'/log,rec)
                    if label not in FAILED_MODELS:
                        STATUS[label]='выполняется'
                    state=export()
                    if state['total']%10==0 or base.parse_answer(raw) is None:
                        print(json.dumps(dict(total=state['total'],models=state['models'],last_task=p['task_id'],run=run,parse_ok=base.parse_answer(raw) is not None),ensure_ascii=False),flush=True)
                count+=1
                retries=0
                done.add((p['task_id'],run))
                break
    with LOCK:
        if label not in FAILED_MODELS:
            STATUS[label]='завершено' if sum(r['model']==label for r in selected_records())==300 else 'выполняется'
        export()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--key-file',type=Path,required=True)
    parser.add_argument('--max-new-per-model',type=int,default=300)
    parser.add_argument('--export-only',action='store_true')
    parser.add_argument('--kilo-workers',type=int,choices=[1,2,3,4],default=1)
    parser.add_argument('--kilo-gap',type=float,default=20)
    args=parser.parse_args()
    if args.kilo_gap<19:
        parser.error('Интервал Kilo должен быть не менее 19 секунд: запас до лимита 200 запросов/час.')
    for model in MODELS:
        if model['provider']=='Kilo Gateway':
            model['gap']=args.kilo_gap
    hashes=json.loads((ROOT/'report/05_input_hashes.json').read_text())
    for path,sha in hashes.items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==sha, 'Изменен входной файл: '+path
    prompts=[json.loads(line) for line in (ROOT/'code/05_requests.jsonl').read_text().splitlines()]
    assert len(prompts)==100 and len({p['task_id'] for p in prompts})==100
    # Чередование A1/A2 позволяет получать завершенные пары инструкций до суточной квоты.
    prompts.sort(key=lambda p:(p['cogneme_id'],p['instruction']))
    prompt_map={p['task_id']:p for p in prompts}
    for r in selected_records():
        assert r['prompt_sha256']==hashlib.sha256(prompt_map[r['task_id']]['prompt'].encode()).hexdigest()
        assert r['run_no'] in (1,2,3)
    manifest=dict(models=MODELS,generation_parameters='default',history=False,cognemes_per_request=1,
                  kilo_workers=args.kilo_workers,kilo_min_start_interval_seconds=args.kilo_gap,
                  excluded_candidate='ALLaM 2 7B: проверочный ответ остается в журнале, не входит в итоговые 900',
                  instructions_unchanged=True)
    (ROOT/'report/05_experiment_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    with LOCK:
        print(json.dumps(export(),ensure_ascii=False),flush=True)
    if args.export_only:
        return
    key=args.key_file.read_text().strip()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2+args.kilo_workers) as pool:
        jobs=[]
        for model in MODELS:
            workers=args.kilo_workers if model['provider']=='Kilo Gateway' else 1
            for slot in range(workers):
                jobs.append(pool.submit(worker,model,prompts[slot::workers],key,args.max_new_per_model))
        try:
            for job in concurrent.futures.as_completed(jobs):
                job.result()
        except BaseException as error:
            STOP.set()
            with LOCK:
                for name in STATUS:
                    if STATUS[name]!='завершено' and not STATUS[name].startswith('остановлено:'):
                        STATUS[name]='остановлено: '+type(error).__name__
                        FAILED_MODELS.add(name)
                export()
            raise
    with LOCK:
        state=export()
        print(json.dumps(state,ensure_ascii=False),flush=True)
        if state['total']==900:
            assert all(n==300 for n in state['models'].values())


if __name__=='__main__':
    main()
