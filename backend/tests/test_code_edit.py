import subprocess
import pytest
import httpx
from app.code_edit import prepare_edit
from app.llm import provider_error


def test_patch_applies_to_real_file(tmp_path):
    source = 'def f():\n    return 1\n'
    result = prepare_edit('app.py', source, 2, 2, '    return 2')
    (tmp_path/'app.py').write_text(source, encoding='utf-8', newline='\n')
    patch = tmp_path/'change.patch'; patch.write_text(result['patch'], encoding='utf-8', newline='\n')
    subprocess.run(['git','apply','--check',str(patch)], cwd=tmp_path, check=True)
    subprocess.run(['git','apply',str(patch)], cwd=tmp_path, check=True)
    assert (tmp_path/'app.py').read_text(encoding='utf-8') == result['content'] == 'def f():\n    return 2\n'

@pytest.mark.parametrize('path,start,end,replacement',[('../a.py',1,1,'x'),('a.py',0,1,'x'),('a.py',1,4,'x'),('a.py',1,1,'def ('),('a.py',1,1,'x=1')])
def test_invalid_edit(path,start,end,replacement):
    with pytest.raises(ValueError): prepare_edit(path,'x=1\n',start,end,replacement)


def test_no_final_newline(tmp_path):
    (tmp_path/'a.txt').write_text('one\ntwo', encoding='utf-8', newline='\n')
    result=prepare_edit('a.txt','one\ntwo',2,2,'three')
    patch=tmp_path/'p.diff'; patch.write_text(result['patch'], encoding='utf-8', newline='\n')
    subprocess.run(['git','apply','--check',str(patch)],cwd=tmp_path,check=True)
    subprocess.run(['git','apply',str(patch)],cwd=tmp_path,check=True)
    assert (tmp_path/'a.txt').read_text(encoding='utf-8')=='one\nthree'


def test_safe_http_diagnostic():
    req=httpx.Request('POST','https://example.com/?key=SECRET')
    err=httpx.HTTPStatusError('SECRET',request=req,response=httpx.Response(429,request=req))
    assert '429' in provider_error(err) and 'SECRET' not in provider_error(err)

@pytest.mark.parametrize('path', ['my file.txt', 'mã nguồn.txt'])
def test_patch_with_local_path(tmp_path, path):
    source = 'one\n'
    (tmp_path / path).write_text(source, encoding='utf-8', newline='\n')
    result = prepare_edit(path, source, 1, 1, 'two')
    patch = tmp_path / 'change.patch'
    patch.write_text(result['patch'], encoding='utf-8', newline='\n')
    subprocess.run(['git', 'apply', str(patch)], cwd=tmp_path, check=True)
    assert (tmp_path / path).read_text(encoding='utf-8') == 'two\n'

@pytest.mark.parametrize('path', ['../escape.txt', '/absolute.txt', '.git/config', 'bad\\name.txt', 'bad\nname.txt', '.. /escape.txt', '.git /config', '.GIT/config'])
def test_reject_unsafe_patch_path(path):
    with pytest.raises(ValueError):
        prepare_edit(path, 'one\n', 1, 1, 'two')