"""Offline regression test of the confirmed V7 alignment mapping."""
from pathlib import Path
from datetime import datetime
from docx import Document
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
import ast
root=Path(__file__).resolve().parents[1]
source=root/'mcp'/'office.py'; tree=ast.parse(source.read_text(encoding='utf-8-sig'))
helper=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_rtl_word_paragraph')
ns={};exec(compile(ast.Module(body=[helper],type_ignores=[]),str(source),'exec'),ns)
doc=Document(); doc.styles['Normal'].paragraph_format.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
h=doc.add_heading('گزارش آزمایشی پایستا',0); b=doc.add_paragraph('این آزمایش جهت متن فارسی و عبارت English را بررسی می‌کند.')
ns['_rtl_word_paragraph'](h,font_name='B Mitra',alignment='right',rtl=True)
ns['_rtl_word_paragraph'](b,font_name='B Mitra',alignment='justify',rtl=True)
out=root/'outputs'/('rtl-verified-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.docx');out.parent.mkdir(exist_ok=True)
doc.save(out); read=Document(out)
assert read.styles['Normal'].paragraph_format.alignment==WD_ALIGN_PARAGRAPH.JUSTIFY
for p,alignment in zip(read.paragraphs,[WD_ALIGN_PARAGRAPH.LEFT,WD_ALIGN_PARAGRAPH.JUSTIFY]):
 assert p.alignment==alignment
 assert p._p.get_or_add_pPr().find(qn('w:bidi')) is not None
 for run in p.runs:
  assert run._r.get_or_add_rPr().find(qn('w:rtl')) is not None
  assert run.font.name=='B Mitra'
print('PASS: V7 XML alignment mapping, RTL and font. Not a visual PDF test.')
print('Test file:',out)
