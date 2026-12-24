from theoffice.tool_feedback import tool_error_feedback


def test_signature_and_validation_message():
    def tool(path, *, mode='secret-default', count=2):
        pass
    result = tool_error_feedback('tool', tool, {'path': 'private document'}, ValueError('Patch did not match'))
    assert result.startswith('ERROR: Patch did not match')
    assert 'tool(path, *, mode=<default>, count=<default>)' in result
    assert 'secret-default' not in result
    assert 'Exception: ValueError' in result
    assert 'Stack:' not in result


def test_runtime_stack_and_redaction():
    def crash():
        raise RuntimeError('failed for sensitive document; api_key=abcd; Authorization: Bearer xyz')
    try:
        crash()
    except RuntimeError as exc:
        result = tool_error_feedback('crash', crash, {'content': 'sensitive document', 'api_key': 'abcd'}, exc)
    assert 'RuntimeError' in result and 'test_tool_feedback.py:' in result
    assert all(secret not in result for secret in ('sensitive document', 'abcd', 'xyz'))
    assert 'raise RuntimeError' not in result


def test_recovery_actions_are_only_supplied_and_recognized():
    def resolve_stall(action, rationale, replacement='', replacement_ids=[]):
        pass
    result = tool_error_feedback('resolve_stall', resolve_stall, {}, ValueError('That action does not match the current stall.'),
                                 {'eligible_actions': ['hold', 'retest', 'retry nonsense']})
    assert 'Currently eligible recovery actions: hold, retest.' in result
    assert 'replan' not in result
    assert 'Currently eligible' not in tool_error_feedback('other', resolve_stall, {}, ValueError('bad'), {'eligible_actions': ['hold']})


def test_missing_callable_and_non_dict_args():
    result = tool_error_feedback('unknown', None, '{bad', ValueError('Expected tool arguments object.'))
    assert result.startswith('ERROR: Expected tool arguments object.')
    assert 'Valid signature:' not in result


def test_url_and_http_auth_credentials_are_redacted():
    result = tool_error_feedback('x', lambda: None, {}, RuntimeError(
        'GET https://user:secret@example.com/path?access_token=abc&mode=read; '
        'Authorization: Basic dXNlcjpwYXNz; Authorization: Bearer bearer-secret'))
    for secret in ('user:secret', 'abc', 'dXNlcjpwYXNz', 'bearer-secret'):
        assert secret not in result
    assert 'https://[redacted]@example.com/path?' in result
    assert 'mode=read' in result


def test_public_verdict_words_remain_in_diagnostics():
    result=tool_error_feedback('finish_review',lambda verdict:None,{'verdict':'pass'},ValueError('Cannot pass while a diagram does not render'))
    assert result.startswith('ERROR: Cannot pass while a diagram does not render')


def test_duplicate_task_guidance_keeps_public_controls_and_redacts_payload():
    from theoffice.collaboration_policy import duplicate_refusal
    task={'id':7,'owner':'Mara','state':'todo'}
    message=duplicate_refusal(task,'Private research notes','confidential source')
    args={'title':'Private research notes','context':'confidential source',
          'owner':'Mara','recipient':'Mara','delivery_scope':'task',
          'deliverable_type':'document','review_mode':'handoff',
          'api_key':'s3cr3t','nested':{'token':'othersecret'}}
    result=tool_error_feedback('create_task',lambda **kwargs:None,args,ValueError(message+' token=s3cr3t othersecret'))
    assert 'send_dm(recipient="Mara", task_id=7' in result
    assert 'task #7' in result
    assert 'Private research notes' not in result and 'confidential source' not in result
    assert 's3cr3t' not in result and 'othersecret' not in result


def test_project_paths_stay_readable_and_payload_stays_redacted():
    # The model's own path is what the error is about; its content and patterns are payload.
    result = tool_error_feedback('edit_file', lambda path, pattern: None, {'path': 'src/app.js', 'pattern': 'secret pattern text'},
                                 ValueError("No occurrences of 'secret pattern text' found in 'src/app.js'"))
    assert "found in 'src/app.js'" in result and 'secret pattern text' not in result
    nested = tool_error_feedback('write_file', lambda path, content: None, {'path': 'notes with spaces\nline', 'content': 'notes with spaces\nline'},
                                 ValueError('notes with spaces\nline is refused'))
    assert 'notes with spaces' not in nested
    keyed = tool_error_feedback('x', lambda **k: None, {'auth': {'path': 'token-value-path'}}, ValueError('bad token-value-path'))
    assert 'token-value-path' not in keyed
