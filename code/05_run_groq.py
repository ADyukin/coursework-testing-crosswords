"""Отдельные независимые обращения к Groq. Без исправления ответов и автоповторов."""
import argparse
import csv
import hashlib
import json
import os
import time
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
MODELS=[('GPT-OSS 120B','openai/gpt-oss-120b'),('GPT-OSS 20B','openai/gpt-oss-20b'),('Qwen3.8 27B','qwen/qwen3.8-27b')]
METHODS=['дефиниция','дескрипция','род – вид','часть – целое','назначение','смена кода','перифраза','расшифровка сокращения','множество','метафора','персоналия','формула','антоним']
FIELDS=['task_id','cogneme_id','instruction','model','model_version','run_no','run_date','raw_answer','parse_ok','predicted_completeness','predicted_definiteness','predicted_sense_method','rationale']
LOG=ROOT/'data/05_groq_responses.jsonl'

def parse_answer(raw):
    decoder=json.JSONDecoder()
    for pos,ch in enumerate(raw):
        if ch!='{':continue
        try:obj,end=decoder.raw_decode(raw[pos:])
        except ValueError:continue
        if not isinstance(obj,dict):continue
        if obj.get('completeness') not in ['полная','неполная']:continue
        if obj.get('definiteness') not in ['однозначная','неоднозначная','неизученная']:continue
        if obj.get('sense_method') not in METHODS:continue
        if not isinstance(obj.get('rationale'),str) or not obj['rationale'].strip():continue
        if obj['completeness']=='полная' and obj['definiteness']=='неизученная':continue
        return obj
    return None

def records():
    if not LOG.exists():return []
    return [json.loads(s) for s in LOG.read_text().splitlines() if s.strip()]

def write_csv(log):
    path=ROOT/'data/05_llm_classification.csv'
    with path.open('w',encoding='utf-8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=FIELDS,delimiter=';');writer.writeheader()
        for rec in log:
            raw=rec['raw_answer'];obj=parse_answer(raw)
            row={k:rec[k] for k in FIELDS[:7]};row.update(raw_answer=raw,parse_ok='да' if obj else 'нет')
            for dest,source in [('predicted_completeness','completeness'),('predicted_definiteness','definiteness'),('predicted_sense_method','sense_method'),('rationale','rationale')]:row[dest]=obj[source] if obj else ''
            writer.writerow(row)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--key-file',type=Path,required=True);parser.add_argument('--max-new',type=int,default=3);parser.add_argument('--interval',type=float,default=5)
    args=parser.parse_args();key=args.key_file.read_text().strip()
    hashes=json.loads((ROOT/'report/05_input_hashes.json').read_text())
    for path,sha in hashes.items():
        if hashlib.sha256((ROOT/path).read_bytes()).hexdigest()!=sha:raise SystemExit('Изменились входные данные: '+path)
    requests=[json.loads(s) for s in (ROOT/'code/05_requests.jsonl').read_text().splitlines()]
    assert len(requests)==100 and len({r['task_id'] for r in requests})==100
    prompts={r['task_id']:r for r in requests}
    log=records();done=set()
    for rec in log:
        ident=(rec['task_id'],rec['model'],rec['run_no']);assert ident not in done;done.add(ident)
        assert rec['prompt_sha256']==hashlib.sha256(prompts[rec['task_id']]['prompt'].encode()).hexdigest()
    if log:write_csv(log)
    added=0
    for prompt in requests:
        for run in range(1,4):
            for label,model_id in MODELS:
                ident=(prompt['task_id'],label,run)
                if ident in done:continue
                if added>=args.max_new:print('Достигнут лимит новых обращений:',added,flush=True);return
                # Ровно одна когнема, одно сообщение, без истории и заданных параметров генерации.
                payload={'model':model_id,'messages':[{'role':'user','content':prompt['prompt']}]}
                req=urllib.request.Request('https://api.groq.com/openai/v1/chat/completions',data=json.dumps(payload,ensure_ascii=False).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json','User-Agent':'coursework-testing/1.0'},method='POST')
                stamp=datetime.now(ZoneInfo('Europe/Moscow')).isoformat()
                try:
                    with urllib.request.urlopen(req,timeout=240) as response:
                        body=json.load(response);headers={k:v for k,v in response.headers.items() if k.lower().startswith(('x-ratelimit','retry-after'))}
                except (urllib.error.URLError,TimeoutError) as err:
                    error={'task_id':prompt['task_id'],'model':label,'run_no':run,'at':stamp,'http_status':getattr(err,'code',None),'reason_type':type(err).__name__}
                    if isinstance(err,urllib.error.HTTPError):
                        # Ответ провайдера сохраняется отдельно, в нем нет заголовка Authorization.
                        error['provider_error']=err.read().decode('utf-8',errors='replace')
                    with (ROOT/'data/05_technical_errors.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(error,ensure_ascii=False)+'\n')
                    print(json.dumps({k:v for k,v in error.items() if k!='provider_error'},ensure_ascii=False),flush=True)
                    print('Остановка при техническом сбое. Полученные ответы сохранены. Автоповторов нет.',flush=True);return
                choices=body.get('choices') or []
                if not choices:raise SystemExit('Провайдер вернул неожиданный ответ без choices. Нужна ручная проверка.')
                raw=choices[0].get('message',{}).get('content')
                if raw is None:raw=''
                if not isinstance(raw,str):raise SystemExit('Неожиданный формат content. Нужна ручная проверка.')
                rec={'task_id':prompt['task_id'],'cogneme_id':prompt['cogneme_id'],'instruction':prompt['instruction'],'model':label,'model_version':body.get('model',model_id),'run_no':run,'run_date':stamp[:10],'requested_model_id':model_id,'request_at':stamp,'prompt_sha256':hashlib.sha256(prompt['prompt'].encode()).hexdigest(),'raw_answer':raw,'provider_response':body,'rate_limit_headers':headers}
                with LOG.open('a',encoding='utf-8') as stream:stream.write(json.dumps(rec,ensure_ascii=False)+'\n');stream.flush();os.fsync(stream.fileno())
                log.append(rec);done.add(ident);write_csv(log);added+=1
                print(json.dumps({'saved':len(log),'task':prompt['task_id'],'model':label,'run':run,'parse_ok':parse_answer(raw) is not None,'usage':body.get('usage'),'limits':headers},ensure_ascii=False),flush=True)
                if args.interval>0 and added<args.max_new:time.sleep(args.interval)
    assert len(log)==900
    print('Все 900 реальных ответов сохранены.',flush=True)

if __name__=='__main__':main()
