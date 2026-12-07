"""Дождаться сбора и построить результаты; квоты не обходятся."""
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]


def main():
    while True:
        status=json.loads((ROOT/'report/05_run_status.json').read_text())
        if status['total']==900:
            run=subprocess.run([sys.executable,str(ROOT/'code/05_analyze_models.py')],capture_output=True,text=True)
            result=dict(at=datetime.now(ZoneInfo('Europe/Moscow')).isoformat(),complete=run.returncode==0,
                        stdout=run.stdout,stderr=run.stderr,
                        note='Расчеты и рисунки сформированы; содержательный разбор ошибок требует проверки авторов.' if run.returncode==0 else 'Расчет не завершен: см. stderr.')
            (ROOT/'report/05_analysis_status.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
            print(json.dumps(result,ensure_ascii=False),flush=True)
            return
        states=list(status['status'].values())
        if len(states)==3 and all(s=='завершено' or s.startswith('остановлено:') for s in states):
            result=dict(at=datetime.now(ZoneInfo('Europe/Moscow')).isoformat(),complete=False,
                        note='Сбор остановлен до 900 ответов. Итоговые метрики не строятся. Продолжение тем же запуском пропускает сохраненные ответы.',
                        collection_status=status)
            (ROOT/'report/05_analysis_status.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
            print(json.dumps(result,ensure_ascii=False),flush=True)
            return
        time.sleep(20)


if __name__=='__main__':
    main()
