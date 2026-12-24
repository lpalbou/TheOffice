import json
import os

import pytest

import theoffice.programs as programs
from theoffice.collaboration_policy import RunWatch
from theoffice.research_tools import RESEARCH_TOOLS


@pytest.mark.parametrize('name', sorted(RESEARCH_TOOLS))
def test_research_progress_is_distinct_and_bounded(name):
    watch=RunWatch('task','document')
    result=json.dumps({'success':True,'metadata':{'success':True}})
    watch.tool(name,{'query':'one'},result,False); watch.end_turn('')
    assert watch.idle==0 and watch.reading==1
    watch.tool(name,{'query':'one'},result,False); watch.end_turn('')
    assert watch.idle==1
    while watch.reading < watch.budget:
        watch.tool(name,{'query':str(watch.reading)},result,False); watch.end_turn('')
    watch.tool(name,{'query':'after budget'},result,False); watch.end_turn('')
    assert watch.idle==1 and watch.reading==watch.budget+1


@pytest.mark.parametrize('failure',[
    {'success':False}, {'metadata':{'success':False}}, {'metadata':{'status_code':503}},
])
def test_failed_research_does_not_count_or_make_retry_new(failure):
    watch=RunWatch('task','document')
    watch.tool('fetch_url',{'url':'https://example.test'},json.dumps(failure),False); watch.end_turn('')
    assert watch.idle==1
    watch.tool('fetch_url',{'url':'https://example.test'},'{"success":true}',False); watch.end_turn('')
    assert watch.idle==2


def test_toolchain_checks_executable_not_language_labels(tmp_path):
    with pytest.raises(ValueError,match='executable preflight command'):
        programs.validate_toolchain({'toolchain':'Rust/Cargo'},tmp_path)
    programs.validate_toolchain({'toolchain':'python3 --version'},tmp_path)
    # A label whose first word matches an executable only case-insensitively (macOS disks): "Python 3" ran python3 on a file "3".
    with pytest.raises(ValueError,match='executable preflight command'):
        programs.validate_toolchain({'toolchain':'Python 3'},tmp_path)
    script=tmp_path/'check'; script.write_text('#!/bin/sh\nexit 0\n'); script.chmod(0o755)
    programs.validate_toolchain({'toolchain':'./check'},tmp_path)
    script.chmod(0o644)
    with pytest.raises(ValueError,match='not executable'):
        programs.validate_toolchain({'toolchain':'./check'},tmp_path)
    programs.validate_toolchain({'toolchain':'./generated/check','setup_command':'python3 setup.py'},tmp_path)


def test_toolchain_relative_symlink_cannot_escape(tmp_path):
    target=tmp_path.parent/'outside-tool'; target.write_text('x'); target.chmod(0o755)
    (tmp_path/'link').symlink_to(target)
    with pytest.raises(ValueError,match='within the project'):
        programs.validate_toolchain({'toolchain':'./link'},tmp_path)
