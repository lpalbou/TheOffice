"""Installation credentials, kept outside room state and public configuration."""
import json
import os
import tempfile
from pathlib import Path

FILENAME = '.endpoint-keys.json'


def load_keys(root):
    path = Path(root) / FILENAME
    if not path.exists():
        return {}
    try:
        os.chmod(path, 0o600)
        data = json.loads(path.read_text())
        if data.get('version') != 1 or not isinstance(data.get('credentials'), list):
            raise ValueError()
        result = {}
        for row in data['credentials']:
            if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ('endpoint_id', 'base_url', 'key')):
                raise ValueError()
            result[(row['endpoint_id'], row['base_url'])] = row['key']
        return result
    except (ValueError, TypeError, AttributeError):
        raise ValueError('The endpoint credential store is invalid; restore it from a backup.') from None


def save_keys(root, keys):
    root = Path(root)
    data = {'version': 1, 'credentials': [
        {'endpoint_id': eid, 'base_url': url, 'key': key}
        for (eid, url), key in sorted(keys.items())
    ]}
    fd, temporary = tempfile.mkstemp(prefix='.endpoint-keys-', suffix='.tmp', dir=root)
    try:
        # mkstemp creates the file with owner-only permissions before any secret is written.
        with os.fdopen(fd, 'w') as stream:
            json.dump(data, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, root / FILENAME)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
