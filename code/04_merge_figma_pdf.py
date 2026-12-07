"""Сборка десяти выгруженных из Figma PDF в порядке задания."""
import argparse
from pathlib import Path
from pypdf import PdfReader, PdfWriter

ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('export_dir',type=Path)
    args=parser.parse_args()
    writer=PdfWriter()
    for i in range(1,11):
        path=args.export_dir/f'page-{i:02d}.pdf'
        reader=PdfReader(path)
        assert len(reader.pages)==1,path
        page=reader.pages[0]
        w,h=float(page.mediabox.width),float(page.mediabox.height)
        # Figma export can use 96 dpi (0.75 pt/px); normalize to physical A4.
        target_w,target_h=841.8897637795277,595.2755905511812
        assert abs(w/h-target_w/target_h)<0.003,(i,w,h)
        if abs(w-target_w)>.1 or abs(h-target_h)>.1:page.scale_to(target_w,target_h)
        writer.add_page(page)
        print(i,round(w,3),round(h,3))
    writer.add_metadata({'/Title':'Основы тестирования — пять обучающих кроссвордов','/Author':'Дюкин А.В., Бакулин И.','/Subject':'Задание 4. Экспорт редактируемых макетов Figma'})
    destination=ROOT/'data/04_crosswords.pdf'
    with destination.open('wb') as stream:writer.write(stream)
    final=PdfReader(destination)
    assert len(final.pages)==10
    assert all(abs(float(p.mediabox.width)-841.8897637795277)<.1 and abs(float(p.mediabox.height)-595.2755905511812)<.1 for p in final.pages)
    print('Итоговый PDF:',destination)

if __name__=='__main__':main()
