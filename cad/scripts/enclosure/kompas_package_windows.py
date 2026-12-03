"""Assemble an offline Windows x64 KOMPAS client using verified vendor archives.

No installer runs. The downloaded Windows binaries are unpacked, not executed.
"""
from pathlib import Path
import ast
import hashlib
import json
import shutil
import struct
import zipfile

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'enclosure/kompas'
CACHE=SOURCE/'_vendor-cache'
OUT=SOURCE/'windows-kit'


def unpack(archive,destination):
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for name in z.namelist():
            assert not name.startswith(('/','\\')) and '..' not in Path(name).parts
        z.extractall(destination)


def main():
    OUT.mkdir(exist_ok=True)
    downloads=json.loads((CACHE/'downloads.json').read_text())
    for item in downloads:
        archive=CACHE/item['file']
        assert hashlib.sha256(archive.read_bytes()).hexdigest()==item['sha256']
        assert item['published_sha256_verified']
    runtime=OUT/'runtime'
    runtime.mkdir(exist_ok=True)
    unpack(CACHE/'python-3.12.10-embed-amd64.zip',runtime)
    packages=runtime/'Lib'/'site-packages'
    packages.mkdir(parents=True,exist_ok=True)
    unpack(CACHE/'pywin32-311-cp312-cp312-win_amd64.whl',packages)
    (runtime/'python312._pth').write_text(
        'python312.zip\n.\n..\nLib/site-packages\nimport site\n',encoding='ascii')
    # An empty local cache package prevents importing another system's makepy cache.
    gen=packages/'win32com'/'gen_py'
    gen.mkdir(exist_ok=True)
    (gen/'__init__.py').write_text('# Local portable makepy cache package.\n',encoding='ascii')
    for name in ('build_kompas_parts.py','kompas_constraints.py','start_windows.py',
                 'dimensions.json','test_native_plan.py','native-operation-plan.json',
                 'geometry-validation.json'):
        shutil.copy2(SOURCE/name,OUT/name)
    start=(SOURCE/'START_WINDOWS.cmd').read_text()
    (OUT/'START_WINDOWS.cmd').write_bytes(start.replace('\r\n','\n').replace('\n','\r\n').encode('utf-8'))
    laser=OUT/'laser-dxf'
    laser.mkdir(exist_ok=True)
    for path in (SOURCE/'laser-dxf').glob('*.dxf'):
        shutil.copy2(path,laser/path.name)
    shutil.copy2(ROOT/'enclosure/parametric'/'laser'/'layout-preview.png',OUT/'PANELS.png')
    readme='''ГОТОВЫЙ ПАКЕТ ДЛЯ ПЕРЕНОСА НА WINDOWS x64

1. Распакуйте ВЕСЬ архив в обычную папку, например Documents\\kompas-kit.
2. Убедитесь, что на компьютере установлен КОМПАС-3D v22 или новее.
3. Откройте КОМПАС, выйдите из редактирования старых эскизов и закройте диалоги.
4. Дважды щёлкните START_WINDOWS.cmd. Ожидайте окончания построения.

Python и pywin32 уже включены. Устанавливать Python, открывать терминал,
скачивать зависимости или иметь права администратора для этого пакета не нужно.
Установленный и зарегистрированный КОМПАС требуется отдельно.

ПОСЛЕ УСПЕШНОГО ЗАПУСКА

В КОМПАС будут созданы и открыты пять отдельных деталей: Bottom, Front, Rear,
Left, Right. В конце активируется дно Bottom, модель вписывается в окно.
Разверните дерево детали: эскизы, выдавливание и вырезы сохранены как
нативные операции КОМПАС. Для просмотра размеров дважды щёлкните эскиз;
после просмотра завершите редактирование эскиза.

Файлы находятся в results\\<дата-время>\\models\\*.m3d.
Рядом есть RESULT.html и session-report.json. Статус SUCCESS означает, что
все пять деталей сохранены, а КОМПАС подтвердил полностью определённое
состояние 17 эскизов после построения операций.

ЕСЛИ ПРОИЗОШЛА ОШИБКА

Передайте SEND_THIS_LOG.zip из новой папки results\\<дата-время>.
Он содержит локальные журналы и отчёт API; ничего не отправляется в интернет.
Файлы DIAGNOSTIC_*.m3d — незавершённые, их не следует считать готовыми.

ЧТО ВКЛЮЧЕНО

Номинальные размеры корпуса 360 x 150 x 65 мм; фанера 3 мм.
Пять нативных деталей создаются при запуске: 17 эскизов, 5 выдавливаний,
12 сквозных вырезов. Геометрия не импортируется из STEP.
Эскизы имеют совпадения углов, H/V, один якорь и управляющие размеры с
переменными. Геометрический план сравнен с согласованными панелями.
Изменение общих размеров: dimensions.json до запуска нового комплекта.
В самих .m3d размеры каждого эскиза редактируемы, но изменение одного файла
не перестраивает автоматически остальные четыре файла.

laser-dxf — готовые контуры 1:1 в миллиметрах для лазера; без компенсации реза.
PANELS.png — предварительный вид раскладки пяти панелей.

ВАЖНО О ПРОВЕРКЕ

Этот пакет собран на Mac. Нативное создание .m3d в КОМПАС здесь не запускалось.
Наличие переносимого Python не заменяет проверку на вашей версии КОМПАС.
Если API не подтвердит состояние эскиза, скрипт остановится с ошибкой.
Программа не называет неподтверждённые детали готовыми.

Технические источники и лицензии: THIRD_PARTY.json, runtime\\LICENSE.txt,
runtime\\Lib\\site-packages\\win32\\license.txt,
runtime\\Lib\\site-packages\\win32com\\License.txt.
'''
    (OUT/'READ_FIRST.txt').write_text(readme,encoding='utf-8-sig')
    (OUT/'THIRD_PARTY.json').write_text(json.dumps({
        'downloads':downloads,'python_version':'3.12.10','python_abi':'cp312',
        'pywin32_version':'311','platform':'win_amd64',
        'sources':['https://docs.python.org/3.12/using/windows.html#the-embeddable-package',
                   'https://github.com/mhammond/pywin32','https://pypi.org/project/pywin32/311/'],
        'kompas_sources':['https://help.ascon.ru/KOMPAS_SDK/23/ru-RU/compiling_python.html',
                          'https://help.ascon.ru/KOMPAS_SDK/24/ru-RU/isketch_constraintsstate.html'],
        'system_installation_performed':False,'windows_binaries_executed_on_build_host':False,
    },indent=2),encoding='utf-8')
    for script in OUT.glob('*.py'):
        ast.parse(script.read_text())
    for rel in ('python.exe','python312.dll'):
        binary=(runtime/rel).read_bytes()
        assert binary[:2]==b'MZ'
        pe=struct.unpack_from('<I',binary,0x3c)[0]
        assert binary[pe:pe+4]==b'PE\0\0'
        assert struct.unpack_from('<H',binary,pe+4)[0]==0x8664
    assert (packages/'pywin32_system32'/'pythoncom312.dll').exists()
    assert (packages/'pywin32_system32'/'pywintypes312.dll').exists()
    assert (packages/'win32'/'win32api.pyd').exists()
    assert (packages/'win32'/'lib'/'pywintypes.py').exists()
    assert (packages/'pythoncom.py').exists()
    assert 'import site' in (runtime/'python312._pth').read_text()
    manifest=[]
    for path in sorted(OUT.rglob('*')):
        if (path.is_file() and path.name != 'PACKAGE_MANIFEST.json'
                and not any(p in ('__pycache__', 'results', '_cache')
                            for p in path.relative_to(OUT).parts)):
            manifest.append(dict(path=str(path.relative_to(OUT)),bytes=path.stat().st_size,
                                 sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    status=dict(files=manifest,native_kompas_run='NOT_RUN',
                archive_contents_verified=True,runtime_architecture='Windows AMD64',
                python_requires_installation=False,requires_installed_kompas=True)
    (OUT/'PACKAGE_MANIFEST.json').write_text(json.dumps(status,indent=2),encoding='utf-8')
    archive=ROOT/'enclosure/kompas/kompas-windows-kit.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for path in sorted(OUT.rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts and not any(
                    p in ('results','_cache') for p in path.relative_to(OUT).parts):
                z.write(path,'Windows_KOMPAS_Kit/'+str(path.relative_to(OUT)))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
    print(json.dumps({'archive':str(archive),'bytes':archive.stat().st_size,
                      'runtime_files':len(manifest),'native_kompas_run':'NOT_RUN'}))


if __name__=='__main__':
    main()
