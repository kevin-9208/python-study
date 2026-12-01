#!/usr/bin/env python3
"""Text to PDF Converter —— 富文本编辑器 + 真正的 PDF 导出（Flask + ReportLab）

运行:  pip install flask reportlab
       python app.py          然后浏览器打开 http://127.0.0.1:5000
"""
import io, re, threading, webbrowser
from html import escape
from html.parser import HTMLParser

from flask import Flask, Response, jsonify, request, send_file
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

app = Flask(__name__)

# ---------------------------------------------------------------- 字体 / 工具
CJK_FONT = "STSong-Light"  # ReportLab 内置中日韩字体，无需额外文件
pdfmetrics.registerFont(UnicodeCIDFont(CJK_FONT))
pdfmetrics.registerFontFamily(CJK_FONT, normal=CJK_FONT, bold=CJK_FONT,
                              italic=CJK_FONT, boldItalic=CJK_FONT)
CJK_RE = re.compile(r"([\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef]+)")
ALIGN = {"left": TA_LEFT, "center": TA_CENTER, "right": TA_RIGHT, "justify": TA_JUSTIFY}
BLOCKS = {"div", "p", "h1", "h2", "h3", "li", "ul", "ol", "blockquote"}
HEAD = {"h1": 24, "h2": 18, "h3": 14}
LEGACY_SIZE = {1: 8, 2: 10, 3: 12, 4: 14, 5: 18, 6: 24, 7: 36}


def map_font(family):
    f = family.lower()
    if any(k in f for k in ("song", "simsun", "ming", "cjk", "宋", "hei", "黑")):
        return CJK_FONT
    if "sans" in f or "helvetica" in f or "arial" in f:
        return "Helvetica"
    if "times" in f or "serif" in f:
        return "Times-Roman"
    if "courier" in f or "mono" in f:
        return "Courier"
    return "Helvetica"


def to_color(v):
    v = (v or "").strip().lower()
    m = re.match(r"rgba?\((\d+)[,\s]+(\d+)[,\s]+(\d+)(?:[,/\s]+([\d.]+))?\)", v)
    if m:
        if m.group(4) is not None and float(m.group(4)) == 0:
            return None
        return "#%02x%02x%02x" % tuple(int(m.group(i)) for i in (1, 2, 3))
    return v if re.fullmatch(r"#[0-9a-f]{3,6}|[a-z]+", v) and v != "transparent" else None


def to_pt(v):
    m = re.match(r"([\d.]+)\s*(pt|px)?$", (v or "").strip().lower())
    if not m:
        return None
    n = float(m.group(1)) * (0.75 if m.group(2) == "px" else 1)
    return round(min(max(n, 4), 200), 1)


def parse_css(s):
    return {k.strip().lower(): v.strip() for k, _, v in
            (p.partition(":") for p in (s or "").split(";")) if k.strip()}


# ------------------------------------------------------- HTML -> Flowables
class Converter(HTMLParser):
    def __init__(self, base_style):
        super().__init__(convert_charrefs=True)
        self.base = base_style
        self.story = []
        self.inl = []            # 行内标签栈: (tag, open, close)
        self.blk = []            # 块级栈: (tag, align)
        self.lists = []          # [type, counter]
        self.bullet = None
        self.reset_line()

    def reset_line(self):
        self.cur = "".join(o for _, o, _ in self.inl)
        self.has_text = False
        self.pending_br = 0

    @property
    def align(self):
        return self.blk[-1][1] if self.blk else "left"

    def flush(self):
        kind = next((t for t, _ in reversed(self.blk) if t in HEAD), None)
        if self.has_text or self.bullet:
            markup = self.cur + "".join(c for _, _, c in reversed(self.inl))
            if not self.has_text:
                markup = "&nbsp;"
            size = HEAD.get(kind, self.base.fontSize)
            if kind:
                markup = f"<b>{markup}</b>"
            depth = len(self.lists)
            st = ParagraphStyle(
                "p", parent=self.base, fontSize=size, alignment=ALIGN.get(self.align, TA_LEFT),
                leftIndent=18 * depth if self.bullet else 0, bulletIndent=18 * depth - 14 if depth else 0,
                spaceBefore=8 if kind else 0, spaceAfter=4 if kind else 0)
            self.story.append(Paragraph(markup, st, bulletText=self.bullet))
            self.bullet = None
        elif self.pending_br:
            self.story.append(Spacer(1, self.base.leading))
        self.reset_line()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        css = parse_css(a.get("style"))
        if tag == "br":
            self.pending_br += 1
            return
        if tag in BLOCKS:
            self.flush()
            al = css.get("text-align") or a.get("align") or self.align
            self.blk.append((tag, al))
            if tag in ("ul", "ol"):
                self.lists.append([tag, 0])
            elif tag == "li":
                if self.lists:
                    self.lists[-1][1] += 1
                    t, n = self.lists[-1]
                    self.bullet = "•" if t == "ul" else f"{n}."
                else:
                    self.bullet = "•"
            return
        op, cl = "", ""
        def add(o, c):
            nonlocal op, cl
            op, cl = op + o, c + cl
        if tag in ("b", "strong"): add("<b>", "</b>")
        if tag in ("i", "em"): add("<i>", "</i>")
        if tag == "u": add("<u>", "</u>")
        if tag in ("s", "strike", "del"): add("<strike>", "</strike>")
        if tag == "a" and a.get("href"):
            add(f'<a href="{escape(a["href"], True)}" color="#1155cc"><u>', "</u></a>")
        if tag in ("font", "span"):
            fw, fs = css.get("font-weight", ""), css.get("font-style", "")
            td = css.get("text-decoration", "") + css.get("text-decoration-line", "")
            if fw == "bold" or (fw.isdigit() and int(fw) >= 600): add("<b>", "</b>")
            if fs == "italic": add("<i>", "</i>")
            if "underline" in td: add("<u>", "</u>")
            if "line-through" in td: add("<strike>", "</strike>")
            name = map_font(css.get("font-family") or a.get("face") or "") \
                if (css.get("font-family") or a.get("face")) else None
            size = to_pt(css.get("font-size"))
            if not size and a.get("size", "").isdigit():
                size = LEGACY_SIZE.get(int(a["size"]))
            col = to_color(css.get("color") or a.get("color"))
            bg = to_color(css.get("background-color") or css.get("background"))
            at = "".join(f' {k}="{v}"' for k, v in
                         (("name", name), ("size", size), ("color", col), ("backColor", bg)) if v)
            if at: add(f"<font{at}>", "</font>")
        self.inl.append((tag, op, cl))
        self.cur += op

    def handle_endtag(self, tag):
        if tag in BLOCKS:
            self.flush()
            if self.blk:
                self.blk.pop()
            if tag in ("ul", "ol") and self.lists:
                self.lists.pop()
            return
        for i in range(len(self.inl) - 1, -1, -1):
            if self.inl[i][0] == tag:
                self.cur += self.inl[i][2]
                del self.inl[i]
                break

    def handle_data(self, data):
        data = data.replace("\r", "").replace("\n", " ")
        if not self.has_text and not data.strip(" \t"):
            return
        self.cur += "<br/>" * self.pending_br
        self.pending_br = 0
        self.has_text = True
        out = escape(data, quote=False).replace("\xa0", "&nbsp;")
        self.cur += CJK_RE.sub(lambda m: f'<font name="{CJK_FONT}">{m.group(1)}</font>', out)


def build_pdf(html, size="A4"):
    page = letter if size == "Letter" else A4
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=12, leading=17, autoLeading="max")
    conv = Converter(base)
    conv.feed(html or "")
    conv.flush()
    buf = io.BytesIO()
    m = 20 / 25.4 * 72
    doc = SimpleDocTemplate(buf, pagesize=page, leftMargin=m, rightMargin=m, topMargin=m,
                            bottomMargin=m, title="Document", author="Text to PDF")
    doc.build(conv.story or [Spacer(1, 12)])
    return buf.getvalue(), doc.page


@app.post("/api/pdf")
def api_pdf():
    d = request.get_json(force=True)
    try:
        data, pages = build_pdf(d.get("html", ""), d.get("size", "A4"))
    except Exception as e:  # 解析失败时给前端一个可读错误
        return jsonify(error=str(e)), 400
    if d.get("count"):
        return jsonify(pages=pages)
    name = re.sub(r'[\\/:*?"<>|]+', "_", d.get("filename") or "document") or "document"
    return send_file(io.BytesIO(data), mimetype="application/pdf",
                     as_attachment=True, download_name=name + ".pdf")


@app.get("/")
def index():
    return Response(PAGE, mimetype="text/html")


# ------------------------------------------------------------------- 前端
PAGE = r"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Text to PDF Converter</title>
<style>
*{box-sizing:border-box}
body{margin:0;font-family:Inter,"Segoe UI",system-ui,sans-serif;color:#1f2937;background:#fff}
header{background:#2b3a4f;color:#fff;padding:14px 0}
.wrap{max-width:1190px;margin:0 auto;padding:0 16px}
header h1{display:inline;font-size:26px;margin:0 16px 0 0}
header span{color:#9aa7b8;font-size:16px}
.crumb{margin:18px 0 22px;color:#64748b;font-size:14px;font-weight:600}
.crumb b{background:#eef0f4;padding:5px 11px;border-radius:6px;margin-left:8px}
.card{border:1px solid #e2e8f0;border-radius:16px;overflow:hidden;background:#fff}
.bar{display:flex;flex-wrap:wrap;align-items:center;gap:4px;padding:10px 14px;background:#f8fafc;border-bottom:1px solid #e2e8f0}
.sep{width:1px;height:26px;background:#e2e8f0;margin:0 6px}
.bar button,.bar select{height:34px;border:1px solid transparent;border-radius:8px;background:transparent;font-size:14px;color:#374151;cursor:pointer;padding:0 9px;min-width:34px}
.bar select{border-color:#e2e8f0;background:#fff;padding:0 6px}
.bar button:hover{background:#eef2f7}.bar button.on{background:#dbeafe;color:#1d4ed8}
.bar button:disabled{opacity:.4}
.clr{position:relative;display:inline-block}
.clr input{position:absolute;inset:0;opacity:0;cursor:pointer;width:100%;height:100%}
.clr button{pointer-events:none;border-bottom:3px solid var(--c)!important;border-radius:6px}
#ed{min-height:540px;padding:34px 40px;outline:0;font:12pt/1.6 Helvetica,Arial,sans-serif;overflow-wrap:anywhere}
#ed:empty:before{content:attr(data-ph);color:#6b7280}
#ed h1{font-size:24pt;margin:.3em 0}#ed h2{font-size:18pt;margin:.3em 0}#ed h3{font-size:14pt;margin:.3em 0}
#ed a{color:#1155cc}#ed.drag{background:#eff6ff}
.stat{padding:12px 16px;font-size:14px;color:#475569;background:#f8fafc;border-top:1px solid #e2e8f0}
.act{display:flex;gap:10px;margin:14px 0 40px;flex-wrap:wrap;align-items:center}
.act button,.act select,.act input{height:38px;border:1px solid #d1d5db;border-radius:8px;background:#fff;padding:0 16px;font-size:14px;cursor:pointer}
.act input{cursor:text;width:150px;padding:0 10px}
.act .pri{background:#dc2626;color:#fff;border-color:#dc2626;font-weight:600}
.act .dng{color:#dc2626;border-color:#fecaca}
</style></head><body>
<header><div class="wrap"><h1>Text to PDF Converter</h1><span>Write, format and export a real PDF.</span></div></header>
<div class="wrap">
<div class="crumb">Tools &nbsp;/ <b>Text to PDF Converter</b></div>
<div class="card">
 <div class="bar" id="bar">
  <button data-c="undo" title="Undo">↶</button><button data-c="redo" title="Redo">↷</button><i class="sep"></i>
  <select id="font"><option>Helvetica</option><option>Times New Roman</option><option>Courier New</option><option value="SimSun">宋体 SimSun</option></select>
  <select id="size"></select>
  <select id="blk"><option value="div">Normal text</option><option value="h1">Heading 1</option><option value="h2">Heading 2</option><option value="h3">Heading 3</option></select><i class="sep"></i>
  <button data-c="bold" title="Bold"><b>B</b></button><button data-c="italic" title="Italic"><i>I</i></button>
  <button data-c="underline" title="Underline"><u>U</u></button><button data-c="strikeThrough" title="Strike"><s>S</s></button><i class="sep"></i>
  <span class="clr" style="--c:#dc2626"><button>A</button><input type="color" id="fc" value="#dc2626" title="Text color"></span>
  <span class="clr" style="--c:#facc15"><button>✎</button><input type="color" id="bc" value="#facc15" title="Highlight"></span><i class="sep"></i>
  <button data-c="insertUnorderedList" title="Bullets">• ≡</button><button data-c="insertOrderedList" title="Numbered">1.≡</button><i class="sep"></i>
  <button data-c="justifyLeft" title="Left">⇤</button><button data-c="justifyCenter" title="Center">↔</button><button data-c="justifyRight" title="Right">⇥</button><i class="sep"></i>
  <button id="lnk" title="Link">🔗</button><button data-c="removeFormat" title="Clear formatting">⌫</button>
 </div>
 <div id="ed" contenteditable="true" spellcheck="false" data-ph="Start writing, paste your text or drop a .txt file here. Select any text to change its font, size, color or highlight, then download a PDF. New here? Press Sample below for an example."></div>
 <div class="stat" id="stat">0 words · 0 characters · 1 page (A4)</div>
</div>
<div class="act">
 <button id="sample">Sample</button><button id="clear" class="dng">Clear</button>
 <input id="fname" value="document" title="File name"><select id="psize"><option>A4</option><option>Letter</option></select>
 <button id="dl" class="pri">Download PDF</button>
</div></div>
<script>
const $=s=>document.querySelector(s), ed=$('#ed');
document.execCommand('styleWithCSS',false,true);
document.execCommand('defaultParagraphSeparator',false,'div');
[8,9,10,11,12,14,16,18,20,24,28,32,36,48].forEach(n=>$('#size').add(new Option(n,n,0,n==12)));
let saved=null;
document.addEventListener('selectionchange',()=>{
  const s=getSelection(); if(s.rangeCount&&ed.contains(s.anchorNode)){saved=s.getRangeAt(0).cloneRange();syncBar()}});
function restore(){ed.focus();if(saved){const s=getSelection();s.removeAllRanges();s.addRange(saved)}}
function cmd(c,v){restore();document.execCommand(c,false,v||null);after()}
function syncBar(){
  document.querySelectorAll('[data-c]').forEach(b=>{try{b.classList.toggle('on',document.queryCommandState(b.dataset.c))}catch(e){}});
  const s=getSelection(); let n=s.anchorNode; if(!n)return; if(n.nodeType==3)n=n.parentNode;
  const cs=getComputedStyle(n), pt=Math.round(parseFloat(cs.fontSize)*.75);
  if([...$('#size').options].some(o=>o.value==pt))$('#size').value=pt;
  const f=cs.fontFamily.toLowerCase(); $('#font').selectedIndex=f.includes('times')?1:f.includes('courier')?2:f.includes('simsun')?3:0;
  const h=n.closest('h1,h2,h3'); $('#blk').value=h?h.tagName.toLowerCase():'div';
}
document.querySelectorAll('[data-c]').forEach(b=>{b.onmousedown=e=>e.preventDefault();b.onclick=()=>cmd(b.dataset.c)});
$('#font').onchange=e=>cmd('fontName',e.target.value);
$('#blk').onchange=e=>cmd('formatBlock',e.target.value);
$('#fc').oninput=e=>{e.target.parentNode.style.setProperty('--c',e.target.value);cmd('foreColor',e.target.value)};
$('#bc').oninput=e=>{e.target.parentNode.style.setProperty('--c',e.target.value);cmd('hiliteColor',e.target.value)};
$('#size').onchange=e=>{
  cmd('fontSize','7');
  ed.querySelectorAll('font[size="7"],span[style*="xxx-large"]').forEach(el=>{
    el.removeAttribute('size');el.style.fontSize=e.target.value+'pt'});after()};
$('#lnk').onmousedown=e=>e.preventDefault();
$('#lnk').onclick=()=>{const u=prompt('Link URL','https://');if(u)cmd('createLink',u)};
ed.addEventListener('paste',e=>{e.preventDefault();document.execCommand('insertText',false,e.clipboardData.getData('text/plain'))});
['dragover','dragleave','drop'].forEach(t=>ed.addEventListener(t,e=>{e.preventDefault();ed.classList.toggle('drag',t=='dragover')}));
ed.addEventListener('drop',e=>{const f=e.dataTransfer.files[0];if(f)f.text().then(t=>{ed.focus();document.execCommand('insertText',false,t)})});
ed.addEventListener('input',after);
let tm;
function after(){
  const t=ed.innerText.replace(/\u00a0/g,' ');
  const w=(t.match(/[\u4e00-\u9fff]|[^\s\u4e00-\u9fff]+/g)||[]).length;
  if(!t.trim()&&ed.innerHTML.indexOf('<')>-1&&!ed.querySelector('ul,ol,h1,h2,h3'))ed.innerHTML='';
  $('#stat').textContent=`${w} words · ${t.replace(/\n/g,'').length} characters · ${pages} page${pages>1?'s':''} (${$('#psize').value})`;
  clearTimeout(tm);tm=setTimeout(count,500);
}
let pages=1;
async function post(extra){
  return fetch('/api/pdf',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({html:ed.innerHTML,size:$('#psize').value,filename:$('#fname').value,...extra})});
}
async function count(){try{const r=await post({count:1});if(r.ok){pages=(await r.json()).pages;after_nocount()}}catch(e){}}
function after_nocount(){const s=$('#stat').textContent.replace(/\d+ pages?/,pages+' page'+(pages>1?'s':''));$('#stat').textContent=s}
$('#psize').onchange=()=>{after()};
$('#dl').onclick=async()=>{
  const r=await post({});if(!r.ok){alert('PDF error: '+((await r.json()).error||r.status));return}
  const a=document.createElement('a');a.href=URL.createObjectURL(await r.blob());
  a.download=($('#fname').value||'document')+'.pdf';a.click();URL.revokeObjectURL(a.href)};
$('#clear').onclick=()=>{if(!ed.innerText.trim()||confirm('Clear all text?')){ed.innerHTML='';after()}};
$('#sample').onclick=()=>{ed.innerHTML=`<h1>Text to PDF 示例</h1><div>Select any text to change its <b>font</b>, <span style="color:#dc2626">color</span> or <span style="background-color:#facc15">highlight</span>. 中文也可以正常导出，例如：你好，世界！</div><div><br></div><h2>Features</h2><ul><li>Bold, <i>italic</i>, <u>underline</u> and <strike>strikethrough</strike></li><li>Bullet &amp; numbered lists</li><li>Links: <a href="https://example.com">example.com</a></li></ul><ol><li>First step</li><li>Second step</li></ol><div style="text-align:center">Centered text</div><div style="text-align:right"><span style="font-family:'Times New Roman';font-size:16pt">Right aligned serif, 16pt</span></div><div><span style="font-family:'Courier New'">Monospace: print("hello")</span></div>`;after()};
after();
</script></body></html>
"""

if __name__ == "__main__":
    threading.Timer(1.0, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(host="127.0.0.1", port=5000, debug=False)
