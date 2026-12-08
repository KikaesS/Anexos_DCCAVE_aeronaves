"""Lectura de fórmulas XLSX y evaluación restringida, sin Microsoft Excel.

No ejecuta macros, enlaces externos ni código de las celdas. Las funciones
no implementadas producen un error explícito. Nunca modifica el libro.
"""
from pathlib import Path
from xml.etree import ElementTree as ET
import hashlib, math, re, zipfile, posixpath

NS={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
    'r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
TOKEN=re.compile(r'''\s*(?:('(?:[^']|'')+'!\$?[A-Za-z]+\$?\d+(?::\$?[A-Za-z]+\$?\d+)?)|(\$?[A-Za-z]+\$?\d+(?::\$?[A-Za-z]+\$?\d+)?)|([A-Za-z_][A-Za-z0-9_.]*)|(\d+(?:\.\d*)?(?:[Ee][+-]?\d+)?|\.\d+)|("(?:[^"]|"")*")|(<=|>=|<>|[+\-*/^(),=<>]))''')


class Formula:
    def __init__(self,s):
        self.tokens=[];self.i=0;pos=0
        while pos<len(s):
            m=TOKEN.match(s,pos)
            if not m:raise ValueError('Sintaxis de fórmula no admitida: '+s[pos:pos+60])
            kind=next(i for i,g in enumerate(m.groups()) if g is not None)
            self.tokens.append((kind,m.group(kind+1)));pos=m.end()
    def take(self):
        if self.i>=len(self.tokens):raise ValueError('Fórmula incompleta')
        token=self.tokens[self.i];self.i+=1;return token
    def peek(self):return self.tokens[self.i][1] if self.i<len(self.tokens) else None
    def parse(self,pmin=0):
        kind,token=self.take()
        if token in ('+','-'):a=('unary',token,self.parse(4))
        elif token=='(':
            a=self.parse()
            if self.take()[1]!=')':raise ValueError('Paréntesis no cerrado')
        elif kind==3:a=('value',float(token))
        elif kind==4:a=('value',token[1:-1].replace('""','"'))
        elif self.peek()=='(':
            self.take();args=[]
            if self.peek()!=')':
                while True:
                    args.append(self.parse())
                    if self.peek()!=',':break
                    self.take()
            if self.take()[1]!=')':raise ValueError('Argumentos no cerrados')
            a=('call',token.upper(),args)
        else:a=('ref',token)
        prec={'=':1,'<>':1,'<':1,'>':1,'<=':1,'>=':1,'+':2,'-':2,'*':3,'/':3,'^':4}
        while self.peek() in prec and prec[self.peek()]>=pmin:
            op=self.take()[1];p=prec[op];a=('op',op,a,self.parse(p if op=='^' else p+1))
        return a


def columnas(s):
    result=0
    for c in s.upper():result=result*26+ord(c)-64
    return result


def letra(i):
    result=''
    while i:i,r=divmod(i-1,26);result=chr(65+r)+result
    return result


def trasladar_formula(text,origen,destino,names):
    """Expande fórmulas compartidas OOXML respetando $ y nombres como p0."""
    def coordinate(address):
        m=re.fullmatch(r'(\$?)([A-Za-z]+)(\$?)(\d+)',address)
        if not m:raise ValueError('Coordenada no admitida: '+address)
        return m
    a=coordinate(origen);b=coordinate(destino)
    dx=columnas(b[2])-columnas(a[2]);dy=int(b[4])-int(a[4])
    def move(address):
        c=coordinate(address);col=columnas(c[2])+(0 if c[1] else dx);row=int(c[4])+(0 if c[3] else dy)
        if min(col,row)<1:raise ValueError('Referencia trasladada fuera de hoja')
        return c[1]+letra(col)+c[3]+str(row)
    pos=0;parts=[]
    while pos<len(text):
        token=TOKEN.match(text,pos)
        if not token:raise ValueError('Fórmula compartida no admitida: '+text)
        kind=next(i for i,g in enumerate(token.groups()) if g is not None)
        original=token.group(kind+1);updated=original
        if kind in (0,1) and original.casefold() not in names:
            prefix='';address=original
            if '!' in original:prefix,address=original.rsplit('!',1);prefix+='!'
            if text[token.end():].lstrip().startswith('('):pass
            else:updated=prefix+':'.join(move(x) for x in address.split(':'))
        parts.append(text[pos:token.start(kind+1)]+updated);pos=token.end()
    return ''.join(parts)


class LibroExcel:
    def __init__(self,path):
        self.path=Path(path).resolve();self.sha256=hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.cells={};self.names={};self.sheets=[]
        with zipfile.ZipFile(self.path) as z:
            if sum(i.file_size for i in z.infolist())>500_000_000:raise ValueError('Libro demasiado grande para el evaluador restringido')
            shared=[]
            if 'xl/sharedStrings.xml' in z.namelist():
                for si in ET.fromstring(z.read('xl/sharedStrings.xml')):
                    shared.append(''.join(t.text or '' for t in si.iter('{'+NS['s']+'}t')))
            book=ET.fromstring(z.read('xl/workbook.xml'))
            rel={e.attrib['Id']:e.attrib['Target'] for e in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
            for n in book.findall('s:definedNames/s:definedName',NS):
                self.names[n.attrib['name'].casefold()]=n.text
            for s in book.find('s:sheets',NS):
                name=s.attrib['name'];self.sheets.append(name)
                target=rel[s.attrib['{'+NS['r']+'}id']]
                target=target.lstrip('/') if target.startswith('/') else posixpath.normpath('xl/'+target)
                if '/worksheets/' not in target:continue
                xmlcells=ET.fromstring(z.read(target)).findall('.//s:sheetData/s:row/s:c',NS)
                shared_formulas={}
                for cell in xmlcells:
                    f=cell.find('s:f',NS)
                    if f is not None and f.attrib.get('t')=='shared' and f.text:
                        shared_formulas[f.attrib['si']]=(cell.attrib['r'],f.text)
                for cell in xmlcells:
                    address=cell.attrib['r'];f=cell.find('s:f',NS);v=cell.find('s:v',NS)
                    typ=cell.attrib.get('t');value=v.text if v is not None else None
                    if typ=='s':value=shared[int(value)]
                    elif typ=='inlineStr':value=''.join(t.text or '' for t in cell.findall('.//s:t',NS))
                    elif typ=='b':value=value=='1'
                    elif typ not in ('str','e') and value is not None:value=float(value)
                    formula=f.text if f is not None else None
                    if f is not None and f.attrib.get('t')=='shared' and not formula:
                        if f.attrib.get('si') not in shared_formulas:raise ValueError('Fórmula compartida sin definición')
                        anchor,source=shared_formulas[f.attrib['si']]
                        formula=trasladar_formula(source,anchor,address,self.names)
                    self.cells[name,address]={'formula':'='+formula if formula else None,'value':value}
        self.ast={}
        for key,row in self.cells.items():
            if row['formula']:
                parser=Formula(row['formula'][1:]);tree=parser.parse()
                if parser.peek() is not None:raise ValueError('Fórmula no consumida en '+str(key))
                self.ast[key]=tree
    def evaluar(self,overrides=None):return EvaluacionExcel(self,overrides or {})
    def verificar_cache_original(self):
        model=self.evaluar();rows=[]
        for (sheet,cell),tree in self.ast.items():
            actual=model.cell(sheet,cell);expected=self.cells[sheet,cell]['value']
            ok=(math.isclose(actual,expected,rel_tol=1e-10,abs_tol=1e-6)
                if isinstance(actual,(float,int)) and isinstance(expected,(float,int)) else actual==expected)
            rows.append({'hoja':sheet,'celda':cell,'evaluado':actual,'guardado':expected,'coincide':ok})
        return {'total':len(rows),'coinciden':sum(r['coincide'] for r in rows),'filas':rows}


class EvaluacionExcel:
    def __init__(self,book,overrides):self.book=book;self.ov=overrides;self.cache={};self.stack=[]
    def cell(self,sheet,cell):
        key=(sheet,cell.replace('$','').upper())
        if key in self.cache:return self.cache[key]
        if key in self.stack:raise ValueError('Referencia circular en Excel: '+str(key))
        if len(self.stack)>100:raise ValueError('Exceso de profundidad en fórmulas')
        self.stack.append(key)
        try:
            if key in self.ov:value=self.ov[key]
            elif key in self.book.ast:value=self.eval(self.book.ast[key],sheet)
            else:value=self.book.cells.get(key,{}).get('value')
            self.cache[key]=value;return value
        finally:self.stack.pop()
    def ref(self,token,sheet):
        named=self.book.names.get(token.casefold())
        if named:return self.ref(named,sheet)
        if token.upper() in ('TRUE','FALSE'):return token.upper()=='TRUE'
        if '!' in token:
            sheet,token=token.rsplit('!',1);sheet=sheet.strip("'").replace("''","'")
        token=token.replace('$','')
        if ':' in token:
            first,last=token.split(':');a=re.fullmatch(r'([A-Za-z]+)(\d+)',first);b=re.fullmatch(r'([A-Za-z]+)(\d+)',last)
            if not a or not b:raise ValueError('Rango no admitido: '+token)
            return [self.cell(sheet,letra(c)+str(r)) for r in range(int(a[2]),int(b[2])+1) for c in range(columnas(a[1]),columnas(b[1])+1)]
        if not re.fullmatch(r'[A-Za-z]+\d+',token):raise ValueError('Nombre desconocido en Excel: '+token)
        return self.cell(sheet,token)
    def eval(self,a,sheet):
        typ=a[0]
        if typ=='value':return a[1]
        if typ=='ref':return self.ref(a[1],sheet)
        if typ=='unary':return (1 if a[1]=='+' else -1)*self.eval(a[2],sheet)
        if typ=='call':
            fn,args=a[1:]
            if fn=='IF':return self.eval(args[1] if self.eval(args[0],sheet) else args[2],sheet)
            if fn=='CHOOSE':return self.eval(args[int(self.eval(args[0],sheet))],sheet)
            vals=[self.eval(x,sheet) for x in args]
            flat=[y for x in vals for y in (x if isinstance(x,list) else [x]) if isinstance(y,(float,int))]
            if fn=='SUM':return sum(flat)
            if fn=='PRODUCT':return math.prod(flat)
            if fn=='MIN':return min(flat)
            if fn=='MAX':return max(flat)
            funcs={'SQRT':math.sqrt,'POWER':pow,'PI':lambda:math.pi,'EXP':math.exp,'LN':math.log,
                   'SIN':math.sin,'COS':math.cos,'TAN':math.tan,'ATAN':math.atan,'ABS':abs,'ROUND':round}
            if fn not in funcs:raise ValueError('Función Excel no implementada: '+fn)
            return funcs[fn](*vals)
        op=a[1];left=self.eval(a[2],sheet);right=self.eval(a[3],sheet)
        if op=='=':return left.casefold()==right.casefold() if isinstance(left,str) and isinstance(right,str) else left==right
        if op=='<>':return not self.eval(('op','=',a[2],a[3]),sheet)
        l=0 if left is None else left;r=0 if right is None else right
        return {'+':lambda:l+r,'-':lambda:l-r,'*':lambda:l*r,'/':lambda:l/r,'^':lambda:l**r,
                '<':lambda:l<r,'>':lambda:l>r,'<=':lambda:l<=r,'>=':lambda:l>=r}[op]()
