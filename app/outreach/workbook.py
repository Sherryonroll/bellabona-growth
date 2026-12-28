"""Small offline OOXML writer for fixed, read-only assessment tables. No formulas or external links."""
import io
import textwrap
from datetime import date
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from ..research.exports import safe

DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
PACKAGE = "http://schemas.openxmlformats.org/package/2006/relationships"
MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml."


def theme():
    colors = dict(dk1="172F26", lt1="FFFFFF", dk2="163D32", lt2="EDF5EB", accent1="167350",
                  accent2="BF432A", accent3="FFE7D6", accent4="90B9A5", accent5="436C4E",
                  accent6="FFF7E2", hlink="17593E", folHlink="803621")
    palette = "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k,v in colors.items())
    fonts = "".join(f'<a:{k}Font><a:latin typeface="Helvetica Neue"/><a:ea typeface=""/>'
                    f'<a:cs typeface=""/></a:{k}Font>' for k in ("major","minor"))
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    lines = "".join(f'<a:ln w="{w}">{fill}<a:prstDash val="solid"/></a:ln>' for w in (6350,12700,19050))
    effects = '<a:effectStyle><a:effectLst/></a:effectStyle>'*3
    return f"""<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Studio">
    <a:themeElements><a:clrScheme name="Forest">{palette}</a:clrScheme>
    <a:fontScheme name="Studio">{fonts}</a:fontScheme><a:fmtScheme name="Studio">
    <a:fillStyleLst>{fill*3}</a:fillStyleLst><a:lnStyleLst>{lines}</a:lnStyleLst>
    <a:effectStyleLst>{effects}</a:effectStyleLst><a:bgFillStyleLst>{fill*3}</a:bgFillStyleLst>
    </a:fmtScheme></a:themeElements></a:theme>"""


def styles():
    fonts = "".join(f'<font><name val="Helvetica Neue"/><sz val="{size}"/><color rgb="FF{color}"/>'
                    f'{"<b/>" if i else ""}</font>'
                    for i,(size,color) in enumerate([(10,"172F26"),(14,"163D32"),(10,"FFFFFF"),(10,"803621")]))
    fills = "".join(f'<fill><patternFill patternType="solid"><fgColor rgb="FF{c}"/>'
                    '<bgColor indexed="64"/></patternFill></fill>' for c in ("163D32","EDF5EB","FFE7D6"))
    formats = [(0,0,0,0),(1,0,1,0),(2,2,2,0),(0,3,0,0),(3,4,0,0),(0,0,0,14)]
    xfs = "".join(f'<xf fontId="{font}" fillId="{fill}" borderId="{border}" numFmtId="{num}" xfId="0" '
                  f'applyAlignment="1" applyFont="1" applyFill="1" applyBorder="1" applyNumberFormat="1">'
                  f'<alignment vertical="center" horizontal="{"center" if i==2 else "general"}" '
                  f'wrapText="{int(i!=1)}"/></xf>' for i,(font,fill,border,num) in enumerate(formats))
    return f"""<styleSheet xmlns="{MAIN}"><fonts count="4">{fonts}</fonts>
    <fills count="5"><fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>{fills}</fills>
    <borders count="3"><border/><border><bottom style="thin"><color rgb="FF90B9A5"/></bottom></border>
    <border><right style="thin"><color rgb="FFFFFFFF"/></right></border></borders>
    <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
    <cellXfs count="6">{xfs}</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/>
    </cellStyles></styleSheet>"""


def cell(ref, value, style):
    if isinstance(value, date):
        value, style = (value-date(1899,12,30)).days, 5
    if type(value) in (float,int):
        return f'<c r="{ref}" s="{style}"><v>{value}</v></c>'
    label = escape(safe(value)).replace("\uffff","").replace("\ufffe","")
    return f'<c r="{ref}" t="inlineStr" s="{style}"><is><t xml:space="preserve">{label}</t></is></c>'


def sheet(name, title, widths, rows, summary):
    cols = "".join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>'
                   for i,w in enumerate([2.83203125,*widths],1))
    body = []
    for n, values in enumerate([[title]+[None]*(len(widths)-1),[name],[],*rows],2):
        fields = []
        lines = 1
        for i,v in enumerate(values):
            style = 1 if n==2 else 2 if n==5 else 3 if n>5 and n%2==0 else 0
            if v in ("Research-hold preview","Research hold","Insufficient evidence","Blocked"):
                style = 4
            fields.append(cell(chr(66+i)+str(n),v,style))
            if n>4:
                lines = max(lines, sum(max(1,len(textwrap.wrap(line, int(widths[i]*.82))))
                                       for line in str(v).split("\n")))
        height = 25 if n==2 else min(405, 14*lines+8) if lines>1 else 17
        body.append(f'<row r="{n}" ht="{height}" customHeight="1">{"".join(fields)}</row>')
    pane = '' if summary else '<pane xSplit="2" ySplit="5" topLeftCell="C6" activePane="bottomRight" state="frozen"/>'
    filters = '' if summary else f'<autoFilter ref="B5:{chr(65+len(widths))}{4+len(rows)}"/>'
    return f"""<worksheet xmlns="{MAIN}"><sheetPr><tabColor rgb="FF163D32"/><pageSetUpPr fitToPage="1"/></sheetPr>
    <sheetViews><sheetView workbookViewId="0" showGridLines="0">{pane}</sheetView></sheetViews>
    <cols>{cols}</cols><sheetData>{"".join(body)}</sheetData>{filters}
    <pageMargins left="0.25" right="0.25" top="0.25" bottom="0.25" header="0.1" footer="0.1"/>
    <pageSetup orientation="landscape" fitToWidth="1" fitToHeight="0"/></worksheet>"""


def workbook(tables):
    out = io.BytesIO()
    with ZipFile(out,"w",ZIP_DEFLATED) as z:
        def rel(key, kind, path):
            return f'<Relationship Id="r{key}" Type="{DOC}/{kind}" Target="{path}"/>'
        def override(path, kind):
            return f'<Override PartName="/xl/{path}" ContentType="{MIME}{kind}+xml"/>'
        z.writestr("_rels/.rels", f'<Relationships xmlns="{PACKAGE}">'+
                   rel(1,"officeDocument","xl/workbook.xml")+'</Relationships>')
        z.writestr("xl/styles.xml",styles())
        z.writestr("xl/theme/theme1.xml",theme())
        links = rel(0,"styles","styles.xml")+rel("theme","theme","theme/theme1.xml")
        types = override("workbook.xml","sheet.main")+override("styles.xml","styles")
        types += ('<Override PartName="/xl/theme/theme1.xml" '
                  'ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>')
        tabs = titles = ""
        for i,(name,title,widths,rows) in enumerate(tables,1):
            path = f"worksheets/sheet{i}.xml"
            z.writestr("xl/"+path,sheet(name,title,widths,rows,i==1))
            tabs += f'<sheet name="{name}" sheetId="{i}" r:id="r{i}"/>'
            if i>1:
                titles += f"""<definedName name="_xlnm.Print_Titles" localSheetId="{i-1}">'{name}'!$1:$5</definedName>"""
            links += rel(i,"worksheet",path)
            types += override(path,"worksheet")
        z.writestr("xl/workbook.xml",f"""<workbook xmlns="{MAIN}" xmlns:r="{DOC}">
            <bookViews><workbookView/></bookViews><sheets>{tabs}</sheets><definedNames>{titles}</definedNames>
            <calcPr calcMode="autoNoTable" iterate="1" iterateCount="100" iterateDelta="0.001"/></workbook>""")
        z.writestr("xl/_rels/workbook.xml.rels",f'<Relationships xmlns="{PACKAGE}">{links}</Relationships>')
        z.writestr("[Content_Types].xml",f"""<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
            <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
            <Default Extension="xml" ContentType="application/xml"/>{types}</Types>""")
    return out.getvalue()
