"""Воспроизводимый обмен CLI для full/quick без модели и реализации бизнес-кода.

Запуск: python3 skills/engine3/benchmarks/sdd_exchange.py --output /tmp/sdd-exchange.json
JSON содержит команды/Markdown и ответы; тексты могут считаться любым токенизатором.
Task/Check заполняются как фикстуры протокола, а не как результаты реального теста.
"""

import argparse
import io
import json
import re
import shlex
import sys
import tempfile
import textwrap
from datetime import datetime, timezone
from pathlib import Path


PROJECT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT))
from skills.engine3.adapters.cli import main
from skills.engine3.core.models.common.builtins import Route

def blocks(path,language):
    return [textwrap.dedent(m.group(2)).strip()+'\n' for m in re.finditer(r'(?m)^([ ]*)```'+language+r'\n(.*?)^\1```',(PROJECT / path).read_text(),re.S)]
def heredoc(block):
    return block.split("<<'EOF'\n",1)[1].split('\nEOF',1)[0]+'\n'
def new_document(path,element):
    text=blocks(path,'markdown')[-1]
    text=re.sub(r', id="[^"]+"','',text)
    text=re.sub(r' \{id="[^"]+"\}','',text)
    text=re.sub(r'^Source:.*\n','',text,flags=re.M)
    return text.replace('t6c9h2q4v8s3c6h5',element)

def measure():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()


    spec='# Второй фактор при входе\n\n## Контекст\n\nСессия требует подтверждения.\n\n## Границы\n\nВторой фактор при открытии сессии.\n'
    contract='# API авторизации {type=contract}\n\nИнтерфейс открытия сессии.\n\n## login\nType: operation\n\nОткрывает пользовательскую сессию.\n'
    plan_template=new_document('presets/default/formats/task.md','0000000000000003')
    report_template=blocks('skills/sdd-apply/SKILL.md','markdown')[0]

    all_traces={}
    for route in (Route.FULL.value, Route.QUICK.value):
        trace=[]
        with tempfile.TemporaryDirectory(prefix='lightspec-token-trace-') as folder:
            root=Path(folder)
            (root/'lightspec.json').write_text(json.dumps({'version':1,'preset':str(PROJECT/'presets/default')}))
            def run(*args,body='',phase=None):
                output=io.StringIO()
                code=main(['--root',str(root),*args],stdin=io.StringIO(body),stdout=output)
                response=output.getvalue()
                assert code==0,(args,response)
                if phase:
                    command=shlex.join(['python3','/tools/lightspec/engine3','--root','/project',*args])
                    trace.append({'phase':phase,'command':args[0],'request':command+('\nSTDIN:\n'+body if body else ''),'response':response})
                if '--text' in args:
                    return response
                return json.loads(response)
            def make_plan(feature,requirement,element,phase=None):
                text=plan_template.replace('0000000000000003',element)
                text=re.sub(r'^Implements:.*$',f'Implements: [Второй фактор](ref:{requirement}), [login](ref:{element})',text,flags=re.M)
                created=run('create','--feature',feature,'plan','--input','-',body=text,phase=phase)
                return created['data']['ids'][1]
            def report(feature,task,phase=None):
                path=root/'specs/new'/feature/'plan.md'
                path.write_text(path.read_text().replace('Status: pending','Status: done'))
                text=report_template.replace('0000000000000004',task)
                text=re.sub(r'Ran: "[^"]+"','Ran: "'+datetime.now(timezone.utc).isoformat()+'"',text)
                return run('create','--feature',feature,'testrun','--input','-',body=text,phase=phase)
            run('new','--feature','base','--input','-',body=spec.replace('# Второй фактор при входе','# Базовая авторизация',1))
            element=run('delta','--feature','base','--path','_contracts/auth-api.md','--input','-',body=contract)['data']['ids'][1]
            requirement=run('delta','--feature','base','--path','auth/login-requirements.md','--input','-',body=new_document('presets/default/formats/requirements.md',element))['data']['ids'][1]
            block=run('delta','--feature','base','--path','auth/login.md','--input','-',body=new_document('presets/default/formats/domain-docs.md',element))['data']['ids'][1]
            run('transition','--feature','base','approve-spec','--confirmed')
            task=make_plan('base',requirement,element)
            run('transition','--feature','base','approve-plan','--confirmed')
            report('base',task)
            run('transition','--feature','base','complete')
            run('transition','--feature','base','close','--confirmed')

            run('bootstrap','--json',phase='spec')
            run('new','--feature','login-mfa','--route',route,'--input','-',body=spec,phase='spec')
            run('search','второй','--format','requirements','--limit','5',phase='spec')
            documents=run('get','auth/login-requirements.md','_contracts/auth-api.md','--feature','login-mfa','--json',phase='spec')['data']['documents']
            for document in documents:
                edit=root/document['edit']
                text=edit.read_text()
                if document['path'].endswith('requirements.md'):
                    text=text.replace('система ДОЛЖНА открыть сессию','система ДОЛЖНА создать сессию только после успешной проверки кода')
                else:
                    text=text.replace('Открывает пользовательскую сессию.', 'Открывает пользовательскую сессию после подтверждения второго фактора.')
                edit.write_text(text)
            run('delta','--feature','login-mfa',phase='spec')
            if route == Route.FULL.value:
                run('transition','--feature','login-mfa','approve-spec','--confirmed',phase='spec')
            document=run('get','auth/login.md','--feature','login-mfa','--json',phase='plan')['data']['documents'][0]
            edit=root/document['edit']
            edit.write_text(edit.read_text().replace('Сессия создаётся после проверки двух факторов.','Сессия создаётся после успешной проверки пароля и кода второго фактора.'))
            run('delta','--feature','login-mfa',phase='plan')
            task=make_plan('login-mfa',requirement,element,phase='plan')
            run('transition','--feature','login-mfa','approve-plan','--confirmed',phase='plan')
            report('login-mfa',task,phase='apply')
            run('transition','--feature','login-mfa','complete',phase='apply')
            run('transition','--feature','login-mfa','close','--confirmed',phase='sync')
        all_traces[route]=trace
    files = [PROJECT / 'skills/rules.md', *sorted((PROJECT / 'skills').glob('sdd-*/SKILL.md')),
             PROJECT / 'skills/delta-examples.md']
    common_files = ['skills/rules.md', 'skills/delta-examples.md']
    loads = {route: common_files + ['skills/sdd-' + stage + '/SKILL.md' for stage in stages]
             for route, stages in ((Route.FULL.value, ('spec', 'plan', 'apply', 'sync')),
                                   (Route.QUICK.value, (Route.QUICK.value, 'spec', 'plan', 'apply', 'sync')))}
    args.output.write_text(json.dumps({'traces': all_traces, 'instruction_files': loads,
        'instructions': {str(path.relative_to(PROJECT)): path.read_text() for path in files}}, ensure_ascii=False, indent=2))
    print(json.dumps({'output': str(args.output), 'calls': {route: len(trace) for route, trace in all_traces.items()}}))


if __name__ == "__main__":
    measure()
