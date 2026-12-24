#!/usr/bin/env python3
"""Compare OpenAI-compatible text and synthetic image requests; no dependencies.

Example: OFFICE_API_KEY=... python scripts/repro_endpoint_image.py --base-url http://host:8086/v1 --model MODEL
The key is read only from OFFICE_API_KEY, never from command-line arguments.
"""
import argparse
import base64
from datetime import datetime, timezone
import json
import os
import urllib.error
import urllib.request

# A valid 1x1 PNG, generated for this probe; no user data.
PNG = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC'


def probe(base_url, model, key, image, timeout):
    content = [{'type': 'text', 'text': 'Describe the image briefly.'},
               {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + PNG}}] if image else 'Reply with the word OK.'
    payload = {'model': model, 'messages': [{'role': 'user', 'content': content}], 'max_tokens': 32, 'stream': False}
    headers = {'Content-Type': 'application/json'}
    if key:
        headers['Authorization'] = 'Bearer ' + key
    request = urllib.request.Request(base_url.rstrip('/') + '/chat/completions', data=json.dumps(payload).encode(), headers=headers, method='POST')
    result = {'request': 'image' if image else 'text', 'timestamp_utc': datetime.now(timezone.utc).isoformat()}
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            result['http_status'] = response.status
            body = response.read(65536)
    except urllib.error.HTTPError as exc:
        result['http_status'] = exc.code
        body = exc.read(65536)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        result['transport_error'] = type(exc).__name__
        return result
    try:
        parsed = json.loads(body)
        if isinstance(parsed, dict) and isinstance(parsed.get('error'), dict):
            error = parsed['error']
            # Error messages can contain credentials or echoed payloads. Only retain
            # a known actionable diagnostic; never dump arbitrary server content.
            message = str(error.get('message', ''))
            error_type = error.get('type')
            if error_type in ('invalid_request_error', 'server_error', 'authentication_error', 'rate_limit_error'):
                result['error_type'] = error_type
            if 'vision encoder' in message.lower():
                result['diagnostic'] = 'server reports a vision encoder error'
            else:
                result['diagnostic'] = 'server returned an error (message omitted)'
        elif isinstance(parsed, dict):
            choices = parsed.get('choices') or []
            result['choices'] = len(choices) if isinstance(choices, list) else 0
            if result['choices']:
                reason = choices[0].get('finish_reason') if isinstance(choices[0], dict) else None
                if reason in ('stop', 'length', 'content_filter', 'tool_calls'):
                    result['finish_reason'] = reason
        else:
            result['diagnostic'] = 'non-object JSON response'
    except (ValueError, UnicodeDecodeError):
        result['diagnostic'] = 'non-JSON response'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', required=True, help='OpenAI-compatible API base URL ending in /v1')
    parser.add_argument('--model', required=True)
    parser.add_argument('--timeout', type=float, default=45)
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error('--timeout must be positive')
    key = os.environ.get('OFFICE_API_KEY', '')
    results = [probe(args.base_url, args.model, key, False, args.timeout), probe(args.base_url, args.model, key, True, args.timeout)]
    print(json.dumps(results, indent=2))
    return 0 if all(200 <= r.get('http_status', 0) < 300 and r.get('choices') for r in results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
