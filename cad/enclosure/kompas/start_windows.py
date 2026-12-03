"""Portable Windows entry point. No installer, network access or global registry changes."""
from __future__ import annotations

from datetime import datetime
import html
import json
import os
from pathlib import Path
import platform
import site
import struct
import sys
import traceback
import zipfile

HERE=Path(__file__).resolve().parent
_DLL_HANDLES=[]


class Tee:
    def __init__(self,console,log):
        self.console=console;self.log=log
    def write(self,text):
        if self.console: self.console.write(text)
        self.log.write(text);self.log.flush()
        return len(text)
    def flush(self):
        if self.console: self.console.flush()
        self.log.flush()


def bootstrap():
    if os.name!='nt' or struct.calcsize('P')!=8:
        raise RuntimeError('This package requires 64-bit Windows.')
    packages=HERE/'runtime'/'Lib'/'site-packages'
    if not packages.is_dir():
        raise RuntimeError('Runtime is missing. Extract the ENTIRE ZIP before running START_WINDOWS.cmd.')
    # _pth isolates this interpreter from the system Python and PYTHONPATH.
    sys.path.insert(0,str(HERE))
    for relative in ('','win32','win32/lib','pythonwin'):
        path=packages/relative
        if str(path) not in sys.path: sys.path.insert(0,str(path))
    _DLL_HANDLES.append(os.add_dll_directory(str(packages/'pywin32_system32')))
    site.addsitedir(str(packages))
    import pywintypes
    import pythoncom
    import win32com
    cache=HERE/'_cache'/'gen_py'
    cache.mkdir(parents=True,exist_ok=True)
    win32com.__gen_path__=str(cache)
    if 'win32com.gen_py' in sys.modules:
        sys.modules['win32com.gen_py'].__path__=[str(cache)]
    from win32com.client import gencache
    gencache.is_readonly=False
    gencache.GetGeneratePath()
    return dict(windows=platform.platform(),python=sys.version,
                pythoncom=str(pythoncom.__file__),pywintypes=str(pywintypes.__file__),
                cache=str(cache),system_python_required=False)


def success_summary(report):
    if report.get('status')!='SUCCESS' or len(report.get('parts',[]))!=5:
        return None
    if {p.get('name') for p in report['parts']}!={'Bottom','Front','Rear','Left','Right'}:
        return None
    if not all(p.get('native_file_created') and p.get('all_sketches_fully_constrained')
               for p in report['parts']):
        return None
    sketches=[s for p in report['parts'] for s in p.get('sketches',[])]
    if len(sketches)!=17:
        return None
    for sketch in sketches:
        for phase in ('state','state_after_operations'):
            state=sketch.get(phase,{})
            if not state.get('fully_constrained') or state.get('state')!='fully_constrained':
                return None
    return dict(parts=5,sketches=17)


def write_result_html(session,report):
    verified=success_summary(report)
    title='Готово: 5 деталей, 17 определённых эскизов' if verified else 'Создание деталей не завершено'
    rows=[]
    for part in report.get('parts',[]):
        rows.append('<h2>'+html.escape(part['name'])+'</h2><p>Файл: models/'+html.escape(part['file'])+'</p><ul>')
        for sketch in part.get('sketches',[]):
            checked=sketch.get('state_after_operations',{}).get('fully_constrained',False)
            rows.append('<li>'+html.escape(sketch['name'])+' — '+('определён' if checked else 'не подтверждён')+'</li>')
        rows.append('</ul>')
    error=('<pre>'+html.escape(report.get('error',''))+'</pre>') if not verified else ''
    (session/'RESULT.html').write_text('<!doctype html><html lang="ru"><meta charset="utf-8">'
        '<title>'+title+'</title><style>body{font:17px system-ui;max-width:850px;margin:40px auto;padding:0 20px}'
        'h1{color:'+('#187248' if verified else '#a12424')+'}pre{white-space:pre-wrap}</style>'
        '<h1>'+title+'</h1><p>Состояние проверяется через API самого КОМПАС после построения операций.</p>'
        +error+''.join(rows)+'<p>В КОМПАС разверните дерево детали. Для просмотра размеров дважды щёлкните эскиз; '
        'после просмотра завершите редактирование эскиза.</p></html>',encoding='utf-8')


def main():
    session=HERE/'results'/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    try:
        session.mkdir(parents=True)
    except OSError:
        print('Cannot write results. Extract the ZIP to a writable folder such as Documents.')
        return 1
    log=(session/'run.log').open('w',encoding='utf-8')
    console_out,console_err=sys.stdout,sys.stderr
    sys.stdout=Tee(console_out,log);sys.stderr=Tee(console_err,log)
    report={};code=1
    try:
        print('Пакет КОМПАС: пять отдельных деталей с эскизами и операциями.',flush=True)
        print('Проверка переносимого Python и библиотек... ',flush=True)
        environment=bootstrap()
        (session/'environment.json').write_text(json.dumps(environment,ensure_ascii=False,indent=2),encoding='utf-8')
        print('Библиотеки готовы. Запуск КОМПАС...',flush=True)
        from build_kompas_parts import main as build
        code=build(['--output',str(session/'models')])
        report_path=session/'models'/'build-report.json'
        if report_path.exists(): report=json.loads(report_path.read_text(encoding='utf-8'))
        if code==0 and success_summary(report):
            print('\nГОТОВО. Создано 5 .m3d; КОМПАС подтвердил 17 определённых эскизов.',flush=True)
            print('Открыта деталь Bottom. Эскизы и операции доступны в её дереве.',flush=True)
        else:
            code=1
            report.setdefault('error','Native creation or constraint verification did not finish successfully.')
            print('\nРЕЗУЛЬТАТ НЕ ПОДТВЕРЖДЁН. Незавершённые детали не считаются готовыми.',flush=True)
    except Exception as exc:
        report=dict(status='FAILED',error=str(exc),traceback=traceback.format_exc())
        traceback.print_exc()
        code=1
    finally:
        try:
            (session/'session-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            write_result_html(session,report)
            print('Отчёт и файлы: '+str(session),flush=True)
            if code:
                print('Для диагностики можно передать файл SEND_THIS_LOG.zip из этой папки.',flush=True)
        finally:
            sys.stdout,sys.stderr=console_out,console_err
            log.close()
        with zipfile.ZipFile(session/'SEND_THIS_LOG.zip','w',zipfile.ZIP_DEFLATED) as z:
            for path in [session/'run.log',session/'environment.json',session/'session-report.json',
                         session/'models'/'build-report.json',session/'RESULT.html']:
                if path.is_file(): z.write(path,str(path.relative_to(session)))
        if os.name=='nt':
            try: os.startfile(str(session))
            except OSError: pass
    return code


if __name__=='__main__':
    raise SystemExit(main())
