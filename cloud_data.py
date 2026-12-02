"""Read-only official refresh for a multi-user deployment."""
import io
import json
import tempfile
import zipfile
from pathlib import Path
import pandas as pd
from fetch_official import fetch
from lottery import COLUMNS, validate

ROOT = Path(__file__).resolve().parent

def check_update(previous, current):
    """Never accept a snapshot that removes or changes published draw records."""
    before = previous.set_index('issue')
    after = current.set_index('issue')
    if not before.index.isin(after.index).all():
        raise ValueError('官方响应缺少已有期号，保留原数据，请稍后重试')
    cols = [c for c in COLUMNS if c not in ('issue','source')]
    if not before[cols].equals(after.loc[before.index,cols]):
        raise ValueError('官方响应与已有记录冲突，保留原数据，需人工核查')

def official_snapshot():
    # Temporary files never replace the bundled database or another visitor's upload.
    with tempfile.TemporaryDirectory(prefix='ssq_') as folder:
        output=Path(folder)/'official.csv'
        fetch(output)
        frame,_=validate(pd.read_csv(output,dtype={'issue':str,'date':str},encoding='utf-8-sig'))
        bundled=ROOT/'data/official.csv'
        if bundled.exists():
            before,_=validate(pd.read_csv(bundled,dtype={'issue':str,'date':str},encoding='utf-8-sig'))
            check_update(before,frame)
        manifest=json.loads(output.with_suffix('.provenance.json').read_text(encoding='utf-8'))
        archive=io.BytesIO()
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
            z.write(output,'official.csv')
            for item in manifest['raw']:
                path=Path(item['file'])
                name='raw/'+path.name
                z.write(path,name)
                item['file']=name
            z.writestr('official.provenance.json',json.dumps(manifest,ensure_ascii=False,indent=2))
        return frame,manifest,archive.getvalue()


def update_error_message(error):
    """Public diagnostics: never expose response bodies, proxy URLs or credentials."""
    import requests
    if isinstance(error, (requests.Timeout, TimeoutError)):
        return '官方接口连接或读取超时，请稍后重试；也可在本机采集后导入CSV。'
    if isinstance(error, requests.HTTPError):
        status = error.response.status_code if error.response is not None else None
        return f'官方接口返回HTTP {status or "错误"}，暂时拒绝或无法处理请求。'
    if isinstance(error, requests.exceptions.JSONDecodeError):
        return '官方接口返回了非JSON内容，可能是访问限制页面，尚未取得开奖数据。'
    if isinstance(error, requests.ConnectionError):
        return '网站服务器无法连接官方接口，请稍后重试；本机能访问不代表云服务器也能访问。'
    if isinstance(error, (ValueError, KeyError, TypeError)):
        return '官方返回格式、分页或历史一致性校验未通过，需要站点维护者查看日志核查。'
    return '更新过程中发生程序异常，需要站点维护者查看日志核查。'

