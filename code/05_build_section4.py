"""Собрать раздел 4 РПЗ из проверенных результатов задания 5. Без вызовов API."""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.shared import Cm, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'report/05_section_4.docx'
MODEL_NAMES=['GPT-OSS 120B','GPT-OSS 20B','Nemotron 3 Ultra']


def number(value,digits=3):
    return f'{value:.{digits}f}'.replace('.',',')


def report_matrix(results):
    """Вертикальный вариант матриц для читаемой вставки на портретный лист."""
    im=Image.new('RGB',(1400,1570),'white');d=ImageDraw.Draw(im)
    fontpath='/System/Library/Fonts/Supplemental/Arial'
    f=lambda n,b=False:ImageFont.truetype(fontpath+(' Bold' if b else '')+'.ttf',n)
    for panel,name in enumerate(MODEL_NAMES):
        top=15+panel*520
        d.text((90,top),name,font=f(42,True),fill='black')
        left,y0,dx,dy=145,top+115,190,76
        for j in range(6):
            label=str(j+1) if j<5 else 'Нет ответа'
            box=d.textbbox((0,0),label,font=f(34,True));w=box[2]-box[0]
            d.text((left+j*dx+(dx-w)/2,top+65),label,font=f(34,True),fill='black')
        matrix=results['confusion_matrices'][name]
        mx=max(1,max(map(max,matrix)))
        for i,row in enumerate(matrix):
            d.text((70,y0+i*dy+18),str(i+1),font=f(38,True),fill='black')
            for j,value in enumerate(row):
                x,y=left+j*dx,y0+i*dy
                shade=255-round(180*value/mx)
                d.rectangle((x,y,x+dx,y+dy),fill=(shade,shade,shade),outline='#999999',width=2)
                label=str(value);box=d.textbbox((0,0),label,font=f(40,True));w=box[2]-box[0]
                d.text((x+(dx-w)/2,y+12),label,font=f(40,True),fill='white' if shade<110 else 'black')
    target=ROOT/'figures/05_report_confusion.png';im.save(target)
    return target


def set_font(style,size,bold=False):
    style.font.name='Times New Roman';style.font.size=Pt(size);style.font.bold=bold
    style.font.color.rgb=RGBColor(0,0,0)
    fonts=style.element.get_or_add_rPr().get_or_add_rFonts()
    for a in ['asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme']:
        fonts.attrib.pop(qn('w:'+a),None)
    for a in ['ascii','hAnsi','eastAsia','cs']:fonts.set(qn('w:'+a),'Times New Roman')


def math_run(text):
    node=OxmlElement('m:r');t=OxmlElement('m:t');t.text=text;node.append(t);return node


def subscript(letter,index):
    node=OxmlElement('m:sSub');e=OxmlElement('m:e');e.append(math_run(letter));sub=OxmlElement('m:sub');sub.append(math_run(index));node.extend([e,sub]);return node


def equation(doc):
    p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.first_line_indent=Cm(0)
    outer=OxmlElement('m:oMathPara');math=OxmlElement('m:oMath');outer.append(math)
    math.append(math_run('κ = '));fraction=OxmlElement('m:f');num=OxmlElement('m:num');den=OxmlElement('m:den')
    num.extend([subscript('p','o'),math_run(' − '),subscript('p','e')])
    den.extend([math_run('1 − '),subscript('p','e')]);fraction.extend([num,den]);math.append(fraction);p._p.append(outer)


def build(save=True, reuse_figures=False):
    h=json.loads((ROOT/'report/05_human_results.json').read_text(encoding='utf-8-sig'))
    r=json.loads((ROOT/'report/05_models_results.json').read_text(encoding='utf-8-sig'))
    assert r['rows']==900 and r['unique_error_cognemes']==4
    matrix_path=ROOT/'figures/05_report_confusion.png'
    if not reuse_figures or not matrix_path.is_file():
        report_matrix(r)
    doc=Document();section=doc.sections[0]
    section.page_width=Cm(21);section.page_height=Cm(29.7)
    section.left_margin=Cm(3);section.right_margin=Cm(1.5)
    section.top_margin=Cm(2.5);section.bottom_margin=Cm(2)
    section.header_distance=Cm(.7);section.footer_distance=Cm(1)
    section.different_first_page_header_footer=False
    normal=doc.styles['Normal'];set_font(normal,12)
    pf=normal.paragraph_format;pf.left_indent=Cm(0);pf.right_indent=Cm(0);pf.first_line_indent=Cm(1)
    pf.space_before=Pt(0);pf.space_after=Pt(0);pf.line_spacing=1;pf.widow_control=True
    normal.paragraph_format.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
    for name,size in [('Title',14),('Heading 1',13),('Heading 2',12),('Caption',11)]:
        set_font(doc.styles[name],size,name!='Caption')
        s=doc.styles[name].paragraph_format;s.first_line_indent=Cm(0);s.left_indent=Cm(0);s.right_indent=Cm(0)
        s.line_spacing=1;s.space_before=Pt(10 if name!='Title' else 0);s.space_after=Pt(6)
        s.keep_with_next=name!='Caption'
    doc.styles['Title'].paragraph_format.alignment=WD_ALIGN_PARAGRAPH.LEFT
    settings=doc.settings.element
    hyph=OxmlElement('w:autoHyphenation');hyph.set(qn('w:val'),'true');settings.append(hyph)
    lang=OxmlElement('w:lang');lang.set(qn('w:val'),'ru-RU');normal.element.get_or_add_rPr().append(lang)
    header=section.header
    p=header.paragraphs[0];p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.first_line_indent=Cm(0)
    p.paragraph_format.space_after=Pt(2)
    field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE')
    run=OxmlElement('w:r');properties=OxmlElement('w:rPr');size=OxmlElement('w:sz');size.set(qn('w:val'),'20');properties.append(size);run.append(properties)
    text=OxmlElement('w:t');text.text='1';run.append(text);field.append(run);p._p.append(field)
    p=header.add_paragraph('Дюкин А. В., Бакулин И. А.   231-329');p.alignment=WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.first_line_indent=Cm(0);p.paragraph_format.space_after=Pt(0)
    for run in p.runs:run.font.size=Pt(10)
    props=doc.core_properties;props.title='Раздел 4 Ветка А Согласие разметчиков и классификация когнем'
    props.author='Дюкин А. В.; Бакулин И. А.';props.subject='Курсовой проект по дисциплине Основы тестирования'

    def paragraph(text):return doc.add_paragraph(text)
    def heading(text,page=False,level=1):
        p=doc.add_paragraph(text,f'Heading {level}')
        p.paragraph_format.page_break_before=page
        return p
    def caption(text,table=False):
        p=doc.add_paragraph(text,'Caption');p.alignment=WD_ALIGN_PARAGRAPH.LEFT if table else WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next=table;p.paragraph_format.space_before=Pt(4);p.paragraph_format.space_after=Pt(6)
        return p
    def table(title,headers,rows,widths):
        caption(title,True)
        t=doc.add_table(rows=1,cols=len(headers));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
        for col,width in zip(t.columns,widths):col.width=Cm(width)
        for cells,values,is_header in [(t.rows[0].cells,headers,True)]+[(t.add_row().cells,row,False) for row in rows]:
            for j,(cell,value,width) in enumerate(zip(cells,values,widths)):
                cell.width=Cm(width);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
                tcPr=cell._tc.get_or_add_tcPr();margins=OxmlElement('w:tcMar')
                for edge in ['top','left','bottom','right']:
                    el=OxmlElement('w:'+edge);el.set(qn('w:w'),'80');el.set(qn('w:type'),'dxa');margins.append(el)
                tcPr.append(margins)
                borders=OxmlElement('w:tcBorders')
                for edge in ['top','left','bottom','right']:
                    el=OxmlElement('w:'+edge);el.set(qn('w:val'),'single');el.set(qn('w:sz'),'4');el.set(qn('w:color'),'D9D9D9');borders.append(el)
                tcPr.append(borders)
                if is_header:
                    shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'E7E7E7');tcPr.append(shade)
                p=cell.paragraphs[0];p.paragraph_format.first_line_indent=Cm(0);p.paragraph_format.space_after=Pt(0)
                p.paragraph_format.line_spacing=1;p.alignment=WD_ALIGN_PARAGRAPH.LEFT if j==0 else WD_ALIGN_PARAGRAPH.CENTER
                run=p.add_run(str(value));run.font.name='Times New Roman';run.font.size=Pt(11);run.bold=is_header
            row=cells[0]._tc.getparent();pr=row.get_or_add_trPr();avoid=OxmlElement('w:cantSplit');pr.append(avoid)
            if is_header:repeat=OxmlElement('w:tblHeader');pr.append(repeat)
        return t
    def figure(filename,title,width=16.5):
        p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.first_line_indent=Cm(0)
        p.paragraph_format.keep_with_next=True;p.paragraph_format.space_before=Pt(6)
        picture=p.add_run().add_picture(str(ROOT/'figures'/filename),width=Cm(width))
        picture._inline.docPr.set('descr',title)
        caption(title)

    doc.add_paragraph('4 Ветка А',style='Title')
    paragraph('Согласие разметчиков и классификация когнем моделями LLM')
    paragraph('В эксперименте сопоставлены независимые разметки двух соавторов и 900 ответов трех языковых моделей. Инструкция A2 с примерами формально оказалась лучше A1 по средней каппе вида когнемы. При этом нулевая каппа A2 и преобладание одного вида в эталоне ограничивают выводы о качестве классификации.')
    heading('4.1 Объект и условия эксперимента')
    paragraph('Исходные данные — 50 когнем дисциплины «Основы тестирования» и две авторские разметки от 6 декабря 2026 года. Первый разметчик — Дюкин А. В., второй — Бакулин И. Разметки объединены по cogneme_id. Картотека, оценки соавторов и тексты инструкций в ходе эксперимента не изменялись; контрольные суммы исходных файлов зафиксированы.')
    table('Таблица 4.1 — Модели и способы доступа',['Модель','Идентификатор версии','API'],[
        ['GPT-OSS 120B','openai/gpt-oss-120b','Groq'],['GPT-OSS 20B','openai/gpt-oss-20b','Groq'],['Nemotron 3 Ultra','nvidia/nemotron-3-ultra-550b-a55b:free','Kilo Gateway']], [3.6,9,3.9])
    paragraph('Обращения выполнялись 6–7 декабря 2026 года. Для каждой когнемы подготовлены A1 без примеров и A2 с пятью примерами: всего 100 текстов запросов. В них подставлялись discipline, word, topic и clue_base; при отсутствии clue_base использовалось clue. Каждый текст отправлен каждой модели три раза: 50 × 2 × 3 × 3 = 900 ответов [1, с. 12–13].')
    paragraph('В одном вызове передавалась одна целевая когнема и одно пользовательское сообщение. История предыдущих обращений не передавалась. Температура, ограничения генерации и другие генерационные параметры явно не задавались и использовались по умолчанию. Ограничение частоты отправки и число параллельных независимых обращений изменялись для соблюдения квот сервисов; к окончанию сбора Nemotron использовались четыре очереди и общий интервал начала запросов не менее 19 секунд.')
    paragraph('Полученные ответы, включая ошибочные, повторно не запрашивались. Повтор разрешался только при техническом сбое без полученного ответа. После пауз сбор продолжался с незавершенных сочетаний когнемы, инструкции, модели и запуска. Полные ответы провайдеров и raw_answer сохранены; итоговый CSV содержит ровно 900 уникальных строк. Проверочный ответ кандидата ALLaM не входит в выбранный набор трех моделей и сохранен отдельно в исходном журнале.')

    heading('4.2 Согласие двух разметчиков',True)
    paragraph('Для полноты, определенности и вида когнемы рассчитаны доля совпадений и каппа Коэна. Вид — сочетание полноты и определенности. Каппа учитывает совпадения, ожидаемые при независимых оценках с теми же распределениями категорий:')
    equation(doc)
    paragraph('Здесь pₒ — наблюдаемая доля совпадений, pₑ — ожидаемая доля. Расчеты проверены точными рациональными числами и независимо через таблицы сопряженности.')
    names={'completeness':'Полнота','definiteness':'Определенность','kind':'Вид когнемы'}
    table('Таблица 4.2 — Согласие разметчиков',['Признак','Совпало','pₒ','pₑ','κ'],[[names[k],f"{v['matches']}/50",number(v['agreement']),number(v['expected_agreement']),number(v['kappa'])] for k,v in h['metrics'].items()],[5.2,2.7,2.8,2.9,2.9])
    figure('05_human_agreement.png','Рисунок 4.1 — Доля совпадений и каппа двух разметчиков')
    paragraph('По виду совпали 13 из 50 оценок: доля согласия 0,260, каппа 0,065. По полноте каппа отрицательная (−0,012): совпадений немного меньше, чем ожидается при независимых оценках с теми же частотами категорий. Наибольшее согласие наблюдается по определенности, однако и здесь каппа невысока — 0,153. Расхождения сохранены как результаты эксперимента.')

    heading('4.3 Формирование эталона',True)
    paragraph('В эталон включены только когнемы, у которых соавторы независимо указали один и тот же вид. Он содержит 13 элементов с ID 2, 6, 9, 25, 28, 29, 32, 33, 36, 37, 39, 42 и 49. Уверенность разметчиков не использовалась как вес.')
    table('Таблица 4.3 — Распределение эталона по видам',['Вид когнемы','Количество'],[[k,v] for k,v in h['reference_distribution'].items()],[12.5,4])
    figure('05_human_confusion.png','Рисунок 4.2 — Матрица расхождений авторских разметок',15)
    paragraph('Диагональ матрицы дает 13 совпадений. Двенадцать эталонных когнем относятся к виду «полная однозначная»; КОНТЕКСТ — к виду «неполная неоднозначная». Остальные три вида в эталоне отсутствуют. Поэтому результаты сравнения с эталоном не характеризуют надежность распознавания всех пяти видов.')

    heading('4.4 Классификация моделей и выбор инструкции',True)
    paragraph('Разбор считался успешным при наличии JSON-объекта с completeness, definiteness, sense_method и rationale, допустимыми значениями и без сочетания «полная + неизученная». Разобраны 856 ответов. Неразобранных ответов — 44: 42 у GPT-OSS 20B и 2 у Nemotron. Их raw_answer сохранены; извлеченные поля в CSV оставлены пустыми, а ответы учтены как неверные [1, с. 13].')
    paragraph('Три запуска сведены к итоговому виду по большинству двух из трех. При трех разных результатах использован запуск 1. Способ задания смысла сводился независимо тем же правилом. Отсутствие разобранной классификации учитывалось как «нет ответа».')
    metrics_rows=[]
    for m in MODEL_NAMES:
        for instruction in ['A1','A2']:
            x=r['metrics'][m][instruction]
            metrics_rows.append([m,instruction]+[number(x[k]['agreement'])+' / '+number(x[k]['kappa']) for k in ['completeness','definiteness','kind']])
    table('Таблица 4.4 — Сравнение с эталоном из 13 когнем',['Модель','Инстр.','Полнота\nдоля / κ','Определенность\nдоля / κ','Вид\nдоля / κ'],metrics_rows,[3.6,1.7,3.7,3.7,3.8])
    figure('05_models_kappa.png','Рисунок 4.3 — Каппа моделей и уровень согласия разметчиков')
    paragraph('Лучшая инструкция по заданному критерию — A2: средняя каппа по виду равна 0,0000 против −0,0204 у A1. Для A2 все три модели отнесли все 13 эталонных когнем к виду «полная однозначная». Совпадение 12/13, или 92,3 %, сочетается с нулевой каппой: результат объясняется преобладанием этого вида в эталоне. У GPT-OSS 20B снижение метрик A1 обусловлено в том числе ошибками записи допустимого значения sense_method.')

    heading('4.5 Устойчивость и способ задания смысла',True)
    paragraph('Устойчивость — доля из всех 50 когнем, для которых три запуска дали один и тот же допустимый вид. Три неразобранных ответа не считались устойчивой классификацией. Совпадение способа задания смысла рассчитано по всем 50 когнемам относительно sense_method картотеки.')
    table('Таблица 4.5 — Устойчивость и совпадение способа смысла',['Модель','Инструкция','Устойчивость','Способ смысла'],[[m,i,number(r['metrics'][m][i]['stability']),number(r['metrics'][m][i]['sense_method_match'])] for m in MODEL_NAMES for i in ['A1','A2']],[5,2.5,4.5,4.5])
    figure('05_models_stability.png','Рисунок 4.4 — Устойчивость моделей для инструкций A1 и A2')
    paragraph('Примеры A2 повысили устойчивость GPT-OSS 20B с 0,260 до 0,840 и Nemotron с 0,740 до 0,820. У GPT-OSS 120B показатель немного снизился: с 0,740 до 0,720. Совпадение способа смысла при A2 выросло у всех моделей, но не достигло единицы: оно составляет 0,620, 0,600 и 0,480 соответственно. Следовательно, влияние примеров зависит от модели и оцениваемого признака.')

    heading('4.6 Матрицы ошибок и попарное согласие',True)
    paragraph('Для A2 построены матрицы: строки — эталон, столбцы — итог модели. Виды обозначены числами в порядке методички: 1 — полная однозначная; 2 — неполная однозначная; 3 — полная неоднозначная; 4 — неполная неоднозначная; 5 — неполная неизученная. «Нет ответа» — отдельный столбец неразобранных итогов.')
    figure(matrix_path.name,'Рисунок 4.5 — Матрицы ошибок трех моделей для инструкции A2',16.5)
    paragraph('У каждой модели 12 наблюдений находятся в ячейке (1, 1), одно — в ячейке (4, 1). Пустые строки отражают отсутствие соответствующих видов в эталоне, а не отсутствие их ошибок на всей картотеке. Итоговых неразобранных ответов по A2 в эталоне нет.')
    table('Таблица 4.6 — Попарное согласие моделей по всем 50 когнемам',['Модели','Доля совпадений','Каппа'],[[p['model_a']+' / '+p['model_b'],number(p['agreement']),number(p['kappa'])] for p in r['pairwise']],[10.1,3.4,3])
    paragraph('Наибольшая попарная каппа получена для GPT-OSS 120B и Nemotron — 0,471. Согласие моделей друг с другом по всем 50 когнемам отличается от согласия с эталоном: оно отвечает на другой вопрос и рассчитано на иной совокупности. Нулевая каппа с эталоном не означает полного отсутствия совпадений между моделями.')

    heading('4.7 Разбор наблюдаемых ошибок')
    paragraph('По обеим инструкциям обнаружены девять случаев несовпадения итогового вида с эталоном, относящиеся к четырем различным когнемам. Требование методички о пяти ошибочных когнемах [1, с. 13] по фактическим результатам не выполнено: пятой подходящей когнемы в итогах эксперимента нет. Ниже разобраны все наблюдаемые случаи. Повторения одного слова у разных моделей или инструкций не считаются разными когнемами.')
    paragraph('Для неразобранных ответов rationale в CSV остается пустым. Приведенное ниже обоснование в таких случаях цитируется отдельно из исходного ответа, без изменения parse_ok или извлеченных полей. Причины расхождений являются интерпретацией наблюдений относительно авторского эталона.')
    for index,e in enumerate(r['errors'],1):
        heading(f"4.7.{index} {e['word']} {e['model']} {e['instruction']}",level=2)
        paragraph('Формула смысла: '+e['clue']+'.')
        paragraph('Эталон: '+e['reference_kind']+'. Итог модели: '+e['kind']+'. Запуски: '+ '; '.join(f'{n} — {k}' for n,k in enumerate(e['runs'],1))+'.')
        rationale=e['rationale']
        if not rationale:
            try:rationale=json.loads(e['raw_answer']).get('rationale','')
            except (ValueError,AttributeError):rationale=''
        paragraph(f"Обоснование модели, запуск {e['rationale_run_no']}: {rationale}")
        if e['kind']=='нет ответа':
            paragraph('Причина: в двух запусках из трех способ смысла записан как «defиниция» или «definiция», то есть с латинскими буквами. Эти значения отсутствуют в допустимом перечне. Полнота и определенность в исходных ответах совпадают с эталоном, однако по правилу задания вся строка не разбирается. Большинство двух неразобранных запусков дает итог «нет ответа». Это ошибка соблюдения формата; она сама по себе не доказывает непонимание термина.')
        else:
            reason='Причина: модель оценила общее описание как достаточное и сузила смысл до юзабилити-тестирования. Авторы согласованно выбрали неполноту и неоднозначность. Формула не уточняет вид окружения или обстоятельств, поэтому оба признака разошлись с эталоном.'
            if e['model']=='Nemotron 3 Ultra':reason+=' Ссылки Nemotron на ISO являются частью ответа модели и не используются здесь как подтвержденный источник определения.'
            paragraph(reason)

    heading('4.8 Выводы по разделу')
    paragraph('Согласие двух разметчиков по виду невысоко: κ = 0,065 при 13 совпадениях из 50. Сформированный эталон содержит преимущественно один вид, что существенно ограничивает оценку многоклассового различения.')
    paragraph('Собраны и сохранены все 900 ответов трех фиксированных моделей. Формально лучшей стала A2 со средней каппой вида 0,0000. Все модели при этой инструкции совпали с эталоном в 12 из 13 случаев, но использовали для эталона только один вид. Поэтому 92,3 % совпадений не являются достаточным свидетельством надежной классификации. Каппа моделей 0 ниже каппы разметчиков 0,065; сравнение следует рассматривать как ориентир, поскольку совокупности из 13 и 50 когнем различаются.')
    paragraph('A2 повысила устойчивость GPT-OSS 20B и Nemotron, а также совпадение способа смысла у всех трех моделей. Часть улучшения GPT-OSS 20B связана с сокращением ошибок формата. Содержательные ошибки и ошибки соблюдения формата необходимо различать при интерпретации результатов.')
    paragraph('Разобраны все девять фактически обнаруженных случаев ошибок на четырех различных когнемах. Недостаточное число различных ошибочных когнем для требуемых пяти и малый несбалансированный эталон зафиксированы как ограничения результата. Исходные авторские оценки и модельные ответы сохранены.')
    heading('Источник методических требований',level=2)
    paragraph('[1] Методические рекомендации по выполнению курсового проекта по дисциплине «Обработка естественного языка и машинный анализ». Вариант 1 «Когнитивный эксперимент: разработка обучающего тематического кроссворда». Московский политехнический университет. Москва, 2026. 20 с. Версия 26.10.2026. Использованы с. 12–13, 17–18.')
    # Удаление декоративной границы Title из исходного шаблона Word.
    for root in [doc.element,doc.styles.element]:
        for border in list(root.iter(qn('w:pBdr'))):border.getparent().remove(border)
    if save:
        doc.save(OUT)
        print(OUT)
    return doc,paragraph,heading,table,figure


if __name__=='__main__':
    build()
