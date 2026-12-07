"""Подготовка 100 запросов по неизменным инструкциям комплекта."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def build_requests():
    source=json.loads((ROOT/'data/02_cognemes.json').read_text())
    cards=source['cognemes']
    assert len(cards)==50 and {c['cogneme_id'] for c in cards}==set(range(1,51))
    result=[]
    for instruction in ['A1','A2']:
        template=(ROOT/f'code/instruction_{instruction}.txt').read_text()
        for card in sorted(cards,key=lambda c:c['cogneme_id']):
            assert 'clue_base' in card
            clue=card['clue_base'] if card['clue_base'] is not None else card['clue']
            assert isinstance(clue,str) and clue.strip()
            values={'discipline':source['discipline'],'word':card['word'],'clue':clue,'topic':card['topic']}
            # Не используем str.format: шаблон содержит буквальный JSON.
            prompt=template
            for name,value in values.items():prompt=prompt.replace('{'+name+'}',value)
            assert all('{'+name+'}' not in prompt for name in values)
            result.append(dict(task_id=f"{instruction}_{card['cogneme_id']:02d}",cogneme_id=card['cogneme_id'],instruction=instruction,clue_source='clue_base' if card['clue_base'] is not None else 'clue',prompt=prompt))
    assert len(result)==100 and len({r['task_id'] for r in result})==100
    return result

def main():
    rows=build_requests()
    destination=ROOT/'code/05_requests.jsonl'
    destination.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
    paths=['data/02_cognemes.json','data/03_annotations_1.csv','data/03_annotations_2.csv','code/instruction_A1.txt','code/instruction_A2.txt']
    hashes={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in paths}
    (ROOT/'report/05_input_hashes.json').write_text(json.dumps(hashes,ensure_ascii=False,indent=2)+'\n')
    print('Подготовлено 100 отдельных запросов; для 3 моделей × 3 повторов требуется 900 ответов.')
    print('clue_base использовано в',sum(r['clue_source']=='clue_base' for r in rows),'запросах, clue — в',sum(r['clue_source']=='clue' for r in rows))

if __name__=='__main__':main()
