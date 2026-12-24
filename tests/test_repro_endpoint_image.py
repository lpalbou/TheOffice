import base64
import importlib.util
import json
import struct
import unittest
from unittest.mock import patch
import zlib

spec = importlib.util.spec_from_file_location('repro', 'scripts/repro_endpoint_image.py')
repro = importlib.util.module_from_spec(spec)
spec.loader.exec_module(repro)


class Response:
    status = 200
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self, limit): return b'{"choices":[{"finish_reason":"stop"}]}'


class ReproTest(unittest.TestCase):
    def test_png_checksums_and_requests(self):
        data = base64.b64decode(repro.PNG)
        self.assertEqual(data[:8], b'\x89PNG\r\n\x1a\n')
        pos = 8
        while pos < len(data):
            length = struct.unpack('>I', data[pos:pos+4])[0]
            chunk = data[pos+4:pos+8+length]
            self.assertEqual(zlib.crc32(chunk), struct.unpack('>I', data[pos+8+length:pos+12+length])[0])
            pos += 12 + length
        with patch.object(repro.urllib.request, 'urlopen', return_value=Response()) as urlopen:
            self.assertEqual(repro.probe('http://localhost/v1', 'model', 'secret', False, 1)['http_status'], 200)
            self.assertIsInstance(json.loads(urlopen.call_args.args[0].data)['messages'][0]['content'], str)
            repro.probe('http://localhost/v1', 'model', 'secret', True, 1)
            content = json.loads(urlopen.call_args.args[0].data)['messages'][0]['content']
            self.assertTrue(content[1]['image_url']['url'].startswith('data:image/png;base64,'))

    def test_arbitrary_error_is_not_echoed(self):
        class ErrorResponse(Response):
            def read(self, limit): return b'{"error":{"type":"secret","message":"secret"}}'
        with patch.object(repro.urllib.request, 'urlopen', return_value=ErrorResponse()):
            self.assertNotIn('secret', json.dumps(repro.probe('http://localhost/v1', 'model', 'secret', True, 1)))


if __name__ == '__main__': unittest.main()
