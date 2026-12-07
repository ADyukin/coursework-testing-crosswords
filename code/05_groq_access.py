"""Проверка Groq. Ключ из буфера сохраняется только во временный файл 0600."""
import json
import os
import re
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

def main():
    value=subprocess.run(['/usr/bin/pbpaste'],capture_output=True,check=True).stdout.decode().strip()
    if not re.fullmatch(r'gsk_[A-Za-z0-9_-]+',value):
        raise SystemExit('В буфере обмена не найден ключ Groq ожидаемого формата. Значение не выводилось.')
    fd,path=tempfile.mkstemp(prefix='coursework_testing_groq_',suffix='.key')
    with os.fdopen(fd,'w') as stream:stream.write(value)
    os.chmod(path,0o600)
    print('Ключ сохранен во временный файл:',path,flush=True)
    req=urllib.request.Request('https://api.groq.com/openai/v1/models',headers={'Authorization':'Bearer '+value,'User-Agent':'coursework-testing/1.0'})
    try:
        with urllib.request.urlopen(req,timeout=30) as resp: result=json.load(resp)
    except urllib.error.HTTPError as error:
        raise SystemExit('Groq вернул HTTP '+str(error.code)+'. Ключ не выводился.') from None
    except urllib.error.URLError:
        raise SystemExit('Не удалось подключиться к Groq. Ключ не выводился.') from None
    public=[{'id':m['id'],'active':m.get('active'),'owned_by':m.get('owned_by')} for m in result['data']]
    print(json.dumps(public,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
